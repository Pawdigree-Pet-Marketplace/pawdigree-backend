import os
import re
import sys
import yaml
from pathlib import Path

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pawdigree.settings")
import django

django.setup()

from drf_spectacular.generators import EndpointEnumerator
from rest_framework.permissions import SAFE_METHODS
from rest_framework.views import APIView

spec = yaml.safe_load(Path("docs/openapi.yml").read_text())
METHODS = ("get", "post", "put", "patch", "delete")
descriptions = {t["name"]: t.get("description", "") for t in spec.get("tags", [])}

GUEST, CUSTOMER, VENDOR, ADMIN, SYSADMIN = "Guest", "Customer", "Vendor", "Admin", "System Admin"
ORDER = [GUEST, CUSTOMER, VENDOR, ADMIN, SYSADMIN]
LOGGED_IN = {CUSTOMER, VENDOR, ADMIN, SYSADMIN}
EVERYONE = LOGGED_IN | {GUEST}
STAFF = {ADMIN, SYSADMIN}

KNOWN = {
    "AllowAny": EVERYONE,
    "IsAuthenticated": LOGGED_IN,
    "IsCustomer": {CUSTOMER},
    "IsVendor": {VENDOR},
    "IsAdmin": STAFF,
    "IsSystemAdmin": {SYSADMIN},
    "IsSystemAdminRoleOnly": {SYSADMIN},
    "IsCustomerOrGuest": {GUEST, CUSTOMER},
    "IsSupportRequester": {CUSTOMER, VENDOR},
    "IsSupportAdmin": STAFF,
}


def roles_for(perm, method):
    """Roles a permission lets through, or None if it is not known."""
    op1 = getattr(perm, "op1_class", None)
    if op1 is not None:
        op2 = getattr(perm, "op2_class", None)
        if op2 is None:
            return None
        a, b = roles_for(op1, method), roles_for(op2, method)
        if a is None or b is None:
            return None
        return a | b if perm.operator_class.__name__ == "OR" else a & b
    name = perm.__name__
    if name == "ProductPermission":
        return EVERYONE if method in SAFE_METHODS else {VENDOR} | STAFF
    if name == "CategoryPermission":
        return EVERYONE if method in SAFE_METHODS else STAFF
    if name == "IsAdminOrReadOnly":
        return LOGGED_IN if method in SAFE_METHODS else STAFF
    return KNOWN.get(name)


def who_can_call(view_cls, method):
    if view_cls.get_permissions is not APIView.get_permissions:
        return "Varies (see view)"
    roles = set(EVERYONE)
    for perm in view_cls.permission_classes:
        allowed = roles_for(perm, method)
        if allowed is None:
            return f"Custom: {getattr(perm, '__name__', perm)}"
        roles &= allowed
    if roles == EVERYONE:
        return "Anyone"
    if roles == LOGGED_IN:
        return "Any logged-in user"
    return ", ".join(r for r in ORDER if r in roles) or "Nobody"


def norm(path):
    """Treat /x/{id}/ and /x/{pk}/ as the same route."""
    return re.sub(r"\{[^}]+\}", "{}", path)


who = {}
for ep in EndpointEnumerator().get_api_endpoints():
    path, method, callback = ep[0], ep[-2], ep[-1]
    who[(norm(path), method.upper())] = who_can_call(callback.cls, method.upper())

# Views that override get_permissions() cannot be read automatically.
# reviews/views.py: reading replies is public, posting one needs a vendor.
who[(norm("/api/reviews/{id}/replies/"), "GET")] = "Anyone"
who[(norm("/api/reviews/{id}/replies/"), "POST")] = "Vendor"

groups = {}
missing = 0
for path, item in spec["paths"].items():
    for m in METHODS:
        op = item.get(m)
        if not op:
            continue
        tag = (op.get("tags") or ["other"])[0]
        sec = op.get("security")
        if not sec:
            auth = "Public"
        elif any(not s for s in sec):
            auth = "Optional token"
        else:
            auth = "Bearer token"
        summary = (op.get("summary") or op.get("operationId") or "").replace("|", "\\|")
        allowed = who.get((norm(path), m.upper()))
        if allowed is None:
            missing += 1
            allowed = "?"
        groups.setdefault(tag, []).append((path, METHODS.index(m), m.upper(), summary, auth, allowed))

total = sum(len(v) for v in groups.values())
out = ["# API Reference", ""]
out.append(f"This is an index of all {total} endpoints, grouped by area. For request and response fields, parameters and to try calls live, use Swagger at `/api/docs/`. The machine-readable schema is `docs/openapi.yml`.")
out += ["", "## How to authenticate", "",
        "1. Log in with the login endpoints under the `auth` group below. The response contains an access token and a refresh token.",
        "2. Send the access token on every protected request: `Authorization: Bearer <access token>`.",
        "3. Access tokens last 15 minutes. Use the refresh endpoint to get a new one; refresh tokens last 7 days and rotate each time they are used.",
        "4. Guests use the cart with the `X-Cart-Token` header.", "",
        "The **Auth** column means: *Public* needs no token, *Optional token* works with or without one, *Bearer token* needs a valid token. The **Who can call it** column lists the roles the endpoint accepts, read from the view's permission classes. *Admin* endpoints also accept System Admin, and a Django superuser passes the `IsAdmin` check but not the checks that read the role directly (see `02-auth-and-roles.md`). Where an endpoint treats reading and writing differently, the column describes the method shown in that row.",
        "", "## Areas", ""]
for tag in sorted(groups):
    out.append(f"- [{tag}](#{tag.lower().replace(' ', '-')}) ({len(groups[tag])})")
out.append("")
for tag in sorted(groups):
    out += [f"## {tag}", ""]
    if descriptions.get(tag):
        out += [descriptions[tag], ""]
    out += ["| Method | Path | What it does | Auth | Who can call it |", "|---|---|---|---|---|"]
    for path, _, method, summary, auth, allowed in sorted(groups[tag], key=lambda r: (r[0], r[1])):
        out.append(f"| {method} | `{path}` | {summary} | {auth} | {allowed} |")
    out.append("")

Path("docs/03-api-reference.md").write_text("\n".join(out))
print(f"Written docs/03-api-reference.md: {total} endpoints in {len(groups)} areas")
if missing:
    print(f"WARNING: no permission info found for {missing} endpoints (shown as ?)")
