import yaml
from pathlib import Path

spec = yaml.safe_load(Path("docs/openapi.yml").read_text())
METHODS = ("get", "post", "put", "patch", "delete")
descriptions = {t["name"]: t.get("description", "") for t in spec.get("tags", [])}

groups = {}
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
        groups.setdefault(tag, []).append((path, METHODS.index(m), m.upper(), summary, auth))

total = sum(len(v) for v in groups.values())
out = ["# API Reference", ""]
out.append(f"This is an index of all {total} endpoints, grouped by area. For request and response fields, parameters and to try calls live, use Swagger at `/api/docs/`. The machine-readable schema is `docs/openapi.yml`.")
out += ["", "## How to authenticate", "",
        "1. Log in with the login endpoints under the `auth` group below. The response contains an access token and a refresh token.",
        "2. Send the access token on every protected request: `Authorization: Bearer <access token>`.",
        "3. Access tokens last 15 minutes. Use the refresh endpoint to get a new one; refresh tokens last 7 days and rotate each time they are used.",
        "4. Guests use the cart with the `X-Cart-Token` header.", "",
        "The **Auth** column means: *Public* needs no token, *Optional token* works with or without one, *Bearer token* needs a valid token. Which role may call an endpoint (customer, vendor, admin, system admin) is written in its description in Swagger.",
        "", "## Areas", ""]
for tag in sorted(groups):
    out.append(f"- [{tag}](#{tag.lower().replace(' ', '-')}) ({len(groups[tag])})")
out.append("")
for tag in sorted(groups):
    out += [f"## {tag}", ""]
    if descriptions.get(tag):
        out += [descriptions[tag], ""]
    out += ["| Method | Path | What it does | Auth |", "|---|---|---|---|"]
    for path, _, method, summary, auth in sorted(groups[tag], key=lambda r: (r[0], r[1])):
        out.append(f"| {method} | `{path}` | {summary} | {auth} |")
    out.append("")

Path("docs/03-api-reference.md").write_text("\n".join(out))
print(f"Written docs/03-api-reference.md: {total} endpoints in {len(groups)} areas")
