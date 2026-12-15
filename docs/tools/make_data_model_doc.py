import enum
import os
import sys
from decimal import Decimal

sys.path.insert(0, os.getcwd())
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "pawdigree.settings")

import django

django.setup()

from django.apps import apps
from django.db.models import CheckConstraint

SKIP = {"auth", "admin", "contenttypes", "sessions", "token_blacklist"}
LOOKUPS = {"lt": "<", "lte": "<=", "gt": ">", "gte": ">=", "in": "in"}


def cell(text):
    return str(text).replace("|", "\\|").replace("\n", " ")


def type_of(f):
    name = type(f).__name__
    if f.is_relation and f.related_model is not None:
        rel = f.related_model
        if isinstance(rel, str):
            return f"{name} -> {rel}"
        return f"{name} -> {rel._meta.app_label}.{rel.__name__}"
    return name


def default_text(d):
    if isinstance(d, enum.Enum):
        return repr(d.value)
    if isinstance(d, Decimal):
        return str(d)
    if callable(d):
        return d.__name__
    return repr(d)


def is_automatic(f):
    return (
        type(f).__name__.endswith("AutoField")
        or getattr(f, "auto_now", False)
        or getattr(f, "auto_now_add", False)
    )


def notes_of(f):
    notes = []
    if f.primary_key:
        notes.append("primary key")
    elif getattr(f, "unique", False):
        notes.append("unique")
    if is_automatic(f):
        notes.append("set automatically")
    if getattr(f, "max_length", None):
        notes.append(f"max {f.max_length}")
    if getattr(f, "max_digits", None):
        notes.append(f"{f.max_digits} digits, {f.decimal_places} decimals")
    if f.has_default():
        notes.append(f"default {default_text(f.default)}")
    if f.choices:
        notes.append("choices: " + ", ".join(str(c[0]) for c in f.flatchoices))
    on_delete = getattr(f.remote_field, "on_delete", None)
    if f.is_relation and on_delete:
        notes.append(f"on delete {on_delete.__name__}")
    if f.help_text:
        notes.append(str(f.help_text))
    return "; ".join(notes)


def value_text(v):
    return repr(v) if isinstance(v, str) else str(v)


def q_text(q):
    parts = []
    for child in q.children:
        if isinstance(child, tuple):
            key, val = child
            field, sep, lookup = key.rpartition("__")
            if sep and lookup in LOOKUPS:
                parts.append(f"{field} {LOOKUPS[lookup]} {value_text(val)}")
            else:
                parts.append(f"{key} = {value_text(val)}")
        else:
            parts.append("(" + q_text(child) + ")")
    text = f" {q.connector} ".join(parts)
    return f"NOT ({text})" if q.negated else text


def constraint_text(c):
    cond = getattr(c, "condition", None)
    when = ""
    if cond is not None:
        when = q_text(cond) if hasattr(cond, "children") else str(cond)
    if isinstance(c, CheckConstraint):
        return f"- Check `{c.name}`: {when}"
    cols = [*c.fields, *(str(e) for e in c.expressions)]
    text = f"- Unique `{c.name}` on {', '.join(cols)}"
    return text + (f" when {when}" if when else "")


def model_table(model):
    lines = [f"### {model.__name__}", ""]
    lines += ["| Field | Type | Null | Blank | Notes |", "|---|---|---|---|---|"]
    fields = list(model._meta.local_fields) + list(model._meta.local_many_to_many)
    for f in fields:
        blank = f.blank and f.editable and not f.primary_key
        lines.append("| `{}` | {} | {} | {} | {} |".format(
            f.name, cell(type_of(f)), "yes" if f.null else "",
            "yes" if blank else "", cell(notes_of(f))))
    extras = [constraint_text(c) for c in model._meta.constraints]
    for group in model._meta.unique_together:
        extras.append("- Unique together: " + ", ".join(group))
    if extras:
        lines += ["", *extras]
    return "\n".join(lines)


from pathlib import Path

PURPOSE = {
    "accounts": "Users, roles, login and registration, Google sign-in, administrator accounts and their audit trail",
    "admin_reports": "Platform-wide reports for administrators",
    "adoptions": "Pet adoption applications and their review",
    "audit": "Audit log of administrator actions",
    "bookings": "Service bookings, availability and administrator booking actions",
    "businesses": "Vendor businesses and their approval",
    "cart": "Shopping cart (including the guest cart)",
    "categories": "Marketplace categories",
    "documents": "Documents uploaded for businesses and their review",
    "favourites": "Customers' saved items",
    "messaging": "Conversations and messages between customers and vendors",
    "notification": "In-app notifications",
    "orders": "Orders, vendor orders and refunds",
    "payments": "Payments, payment gateways (Pesapal and a sandbox) and payment refunds",
    "pets": "Pet listings",
    "products": "Product listings",
    "reports": "Reports submitted by users",
    "reviews": "Reviews and vendor replies",
    "services": "Vendor services",
    "support": "Support requests, messages and attachments",
    "wallets": "Vendor wallet ledger, withdrawals and payout methods",
}

INTRO = """# Data Model

Every table in this file is generated from the Django model definitions, so it matches the code. Regenerate it with `python docs/tools/make_data_model_doc.py` (see `README.md`).

How to read the tables:

- **Null**: the database column can hold NULL.
- **Blank**: the field can be left empty when it is validated. Text fields then store an empty string.
- **Notes**: keys, maximum lengths, digits for money fields, defaults, allowed choices, and what happens to this row when the related row is deleted (`PROTECT` blocks the deletion, `CASCADE` deletes this row too, `SET_NULL` clears the link).
- "Set automatically" fields are filled in by the system.
"""

wanted = set(sys.argv[1:])
by_app = {}
for m in apps.get_models():
    label = m._meta.app_label
    if label in SKIP or (wanted and label not in wanted):
        continue
    by_app.setdefault(label, []).append(m)

lines = [INTRO]
total = 0
for app in sorted(by_app):
    lines.append(f"## {app}\n")
    if app in PURPOSE:
        lines.append(PURPOSE[app] + ".\n")
    for m in sorted(by_app[app], key=lambda m: m.__name__):
        lines.append(model_table(m) + "\n")
        total += 1
text = "\n".join(lines)

if wanted:
    print(text)
else:
    rules = Path("docs/tools/data_model_rules.md")
    if rules.exists():
        text += "\n" + rules.read_text()
    Path("docs/04-data-model.md").write_text(text)
    print(f"Written docs/04-data-model.md: {total} models in {len(by_app)} apps")
