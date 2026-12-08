import re
from pathlib import Path

APPS = """accounts admin_reports adoptions audit bookings businesses cart categories common
comparisons countries documents favourites marketplace messaging notification orders
payments pets private_documents products reports reviews services transactions""".split()

PURPOSE = {
    "accounts": "Users, roles, login and registration, Google sign-in, administrator accounts and their audit trail",
    "admin_reports": "Platform-wide reports for administrators",
    "adoptions": "Pet adoption applications and their review",
    "audit": "Audit log of administrator actions",
    "bookings": "Service bookings, availability and administrator booking actions",
    "businesses": "Vendor businesses and their approval",
    "cart": "Shopping cart (including the guest cart)",
    "categories": "Marketplace categories",
    "common": "Shared permissions, middleware and the health-check view",
    "comparisons": "Item comparisons",
    "countries": "Country phone codes",
    "documents": "Documents uploaded for businesses and their review",
    "favourites": "Customers' saved items",
    "marketplace": "Supporting app (see its models)",
    "messaging": "Conversations and messages between customers and vendors",
    "notification": "In-app notifications",
    "orders": "Orders, vendor orders and refunds",
    "payments": "Payments, payment gateways (Pesapal and a sandbox) and payment refunds",
    "pets": "Pet listings",
    "private_documents": "Supporting app (see its models)",
    "products": "Product listings",
    "reports": "Reports submitted by users",
    "reviews": "Reviews and vendor replies",
    "services": "Vendor services",
    "transactions": "Vendor transactions and the vendor dashboard statistics",
}

settings = Path("pawdigree/settings.py").read_text()
block = re.search(r"INSTALLED_APPS\s*=\s*\[(.*?)\n\]", settings, re.S).group(1)
installed = {s.split(".")[0] for s in re.findall(r"""['"]([\w.]+)['"]""", block)}

urls = Path("pawdigree/urls.py").read_text()
prefixes = {}
for prefix, app in re.findall(r"""path\(\s*['"]([^'"]+)['"]\s*,\s*include\(\s*['"](\w+)\.""", urls):
    prefixes.setdefault(app, []).append("`/" + prefix + "`")

def model_names(app):
    files = list(Path(app).glob("models.py")) + list(Path(app).glob("models/*.py"))
    names = []
    for f in files:
        for m in re.finditer(r"^class (\w+)\(([^)]*)\):", f.read_text(), re.M):
            if "Model" in m.group(2) and "Choices" not in m.group(2):
                body = f.read_text()[m.end():]
                nxt = re.search(r"^class ", body, re.M)
                body = body[: nxt.start()] if nxt else body
                if "abstract = True" in body:
                    continue
                names.append(m.group(1))
    return names

rows = ["| App | What it does | URL prefix | Models |", "|---|---|---|---|"]
for app in APPS:
    if not Path(app).is_dir():
        continue
    models = model_names(app)
    if models and app not in installed:
        print(f"WARNING: {app} has models but is not in INSTALLED_APPS")
    rows.append("| `{}` | {} | {} | {} |".format(
        app, PURPOSE.get(app, ""), "<br>".join(prefixes.get(app, [])) or "-",
        ", ".join(models) or "-"))

doc = """# Overview and Architecture

Pawdigree is a pet services marketplace for Uganda. Vendors list pets, products and services, customers buy, book and adopt, and administrators approve and oversee the platform. One Django backend serves every client.

## 1. System overview

```mermaid
flowchart LR
  M[Main web app<br/>dev.pawdigree.org] --> N[nginx + HTTPS]
  A[Admin portal<br/>admin-dev.pawdigree.org] --> N
  N -->|api-dev.pawdigree.org| G[gunicorn: Django REST API]
  G --> D[(PostgreSQL)]
  G --> C[Cloudinary: media files]
  G --> E[Brevo: email]
  G <--> P[Pesapal: payments]
  G --> Go[Google: sign-in token check]
```

Both web apps are static builds served by nginx. They call the API at `api-dev.pawdigree.org`. See `05-deployment.md` for how it is hosted.

## 2. Technology

| Area | Choice |
|---|---|
| Backend | Django 5.2 with Django REST Framework |
| Database | PostgreSQL (connection from `DATABASE_URL`) |
| Authentication | JWT (SimpleJWT) with refresh-token rotation and a blacklist; Google sign-in |
| API documentation | drf-spectacular (Swagger at `/` and `/api/docs/`, schema in `docs/openapi.yml`) |
| Static files | WhiteNoise, collected into `staticfiles/` |
| Media files | Cloudinary when its variables are set, otherwise the local `media/` folder |
| Email | Brevo through django-anymail (console backend in development) |
| Payments | Pesapal gateway, plus a sandbox gateway for development |
| Cache and throttling | Database cache, or Redis when `REDIS_URL` is set |
| Phone numbers | `phonenumber_field`, numbers without a `+` are read as Ugandan |

## 3. Users and roles

| Role | Description |
|---|---|
| `CUSTOMER` | Buys, books, adopts, reviews, messages vendors |
| `VENDOR` | Manages businesses, listings, orders, bookings and messages |
| `ADMIN` | Platform administration (approvals, bookings, orders, reports) |
| `SYSTEM_ADMIN` | Everything an admin can do, plus creating and managing administrator accounts |

The first SYSTEM_ADMIN is created with `python manage.py create_system_admin` (see `05-deployment.md`). The last active SYSTEM_ADMIN cannot be deactivated.

## 4. Authentication and sessions

- Access tokens last 15 minutes and refresh tokens 7 days. Refresh tokens rotate on use and the old one is blacklisted.
- A session ends 30 days after the actual login, however often the refresh token has been rotated.
- Guests can use a cart through the `X-Cart-Token` header.
- Login, password reset, verification and report submission are rate-limited.

## 5. Conventions

- Stored times are UTC. Weekly service slots are plain times, turned into exact moments using `Africa/Kampala`.
- Currency is UGX.
- API routes live under `/api/`, grouped by app (see the table below).

## 6. Apps

@@TABLE@@
"""

Path("docs/01-overview-architecture.md").write_text(doc.replace("@@TABLE@@", "\n".join(rows)))
print("Written docs/01-overview-architecture.md")
