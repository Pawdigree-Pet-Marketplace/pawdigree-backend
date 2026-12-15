# Pawdigree Backend Documentation

| File | Contents |
|---|---|
| `01-overview-architecture.md` | System overview, technology, roles, authentication, apps |
| `02-auth-and-roles.md` | Roles, permission rules, sign-in, sessions, account status, administrator invitations |
| `03-api-reference.md` | Index of every API endpoint (generated) |
| `05-deployment.md` | Hosting, deploying, backups, scheduled jobs, HTTPS |
| `openapi.yml` | Machine-readable API schema (generated) |

## Regenerating the generated files

Run from the repository root with the virtual environment active:

```bash
python manage.py spectacular --file docs/openapi.yml
python docs/tools/make_api_doc.py
python docs/tools/make_architecture_doc.py
```

Do this after changing endpoints or models, and again just before handover.
