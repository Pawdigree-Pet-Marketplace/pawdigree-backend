# Deployment and Operations

Pawdigree runs on a single DigitalOcean droplet (`pdg-genesis`, user `pdg1`). Nginx serves HTTPS for three sites and forwards API traffic to gunicorn. Certificates come from Let's Encrypt (Certbot).

## 1. What runs where

| Site | Domain | What it is | Location on the server |
|---|---|---|---|
| Backend API | `api-dev.pawdigree.org` | Django REST API, proxied to gunicorn | `/var/www/app/pawdigree-backend` |
| Customer web app | `dev.pawdigree.org` | Static build of the frontend | `/var/www/app/pawdigree-frontend/dist` |
| Admin web app | `admin-dev.pawdigree.org` | Static build of the admin portal | `/var/www/app/pawdigree-admin/dist` |

Nginx config files are in `/etc/nginx/sites-enabled/`: `pawdigree-api`, `pawdigree-web`, `pawdigree-admin-web`. Port 80 redirects to HTTPS (Certbot-managed). The backend is deployed from the `dev` branch.

## 2. Backend service

The backend runs as the systemd service `gunicorn` (`/etc/systemd/system/gunicorn.service`):

- 3 gunicorn workers, listening on the unix socket `/run/gunicorn/gunicorn.sock`
- Runs as user `pdg1`, group `www-data`
- Loads environment variables from `/var/www/app/pawdigree-backend/.env`
- Starts after PostgreSQL, and restarts automatically if it stops (`Restart=always`)

Nginx for the API (`pawdigree-api`):
- `/static/` is served directly from `pawdigree-backend/staticfiles/`
- `/media/` is served directly from `pawdigree-backend/media/`
- Everything else is proxied to the gunicorn socket, with the `Host`, `X-Forwarded-For` and `X-Forwarded-Proto` headers set
- Maximum upload size is 20 MB

## 3. Environment variables (`.env`)

The `.env` file lives only on the server and is never committed. Variable names currently set:

| Variable | Purpose |
|---|---|
| `DEBUG` | Must be `False` in production |
| `SECRET_KEY` | Django secret key (the app refuses to start without it) |
| `ALLOWED_HOSTS` | Comma-separated hostnames the API accepts |
| `DATABASE_URL`, `DB_PASSWORD` | PostgreSQL connection |
| `FRONTEND_URL` | Customer web origin (CORS) and base of password-reset links |
| `ADMIN_FRONTEND_URL` | Admin portal origin (CORS) and base of admin invite links |
| `HTTPS_ENABLED` | Turns on the HTTPS redirect, secure cookies and HSTS |
| `BREVO_API_KEY`, `EMAIL_*`, `DEFAULT_FROM_EMAIL` | Outgoing email |
| `EMAIL_LOGO_URL`, `EMAIL_ASSETS_URL` | Images used in emails |
| `GOOGLE_CLIENT_ID` | Google sign-in token check |
| `PAYMENT_GATEWAY_CLASS` | Which payment gateway is active (sandbox or Pesapal) |
| `PESAPAL_CONSUMER_KEY`, `PESAPAL_CONSUMER_SECRET`, `PESAPAL_IPN_ID` | Pesapal credentials |
| `SANDBOX_PAYMENT_PAGE` | Frontend page used by the sandbox gateway |
| `SYSTEM_ADMIN_EMAIL`, `SYSTEM_ADMIN_PASSWORD` | Read by `python manage.py create_system_admin --noinput` to create the first SYSTEM_ADMIN account (safe to run more than once) |

Optional variables that have defaults in `settings.py`: `PESAPAL_BASE_URL`, `PESAPAL_CALLBACK_URL`, `PESAPAL_CANCEL_URL`, `PAYMENT_AVAILABLE_METHODS`, `REDIS_URL`, `NUM_PROXIES`, and the Cloudinary variables.

After editing `.env`, restart the service: `sudo systemctl restart gunicorn`.

## 4. Deploying an update

Scripts in `/home/pdg1/`:

| Script | What it does |
|---|---|
| `deploy-backend.sh` | `git pull`, `pip install -r requirements.txt`, `migrate`, `collectstatic`, `createcachetable`, restart gunicorn |
| `deploy-frontend.sh` | `git pull`, `npm ci`, `npm run build` |
| `deploy-admin.sh` | `git pull`, `npm ci`, `npm run build` |

Usage:
```bash
~/deploy-backend.sh
~/deploy-frontend.sh
~/deploy-admin.sh
```

The frontend and admin builds need no restart, because nginx serves the new `dist/` files straight away. Every script stops at the first error (`set -euo pipefail`), so a failed step does not continue.

## 5. Daily operations

```bash
sudo systemctl status gunicorn --no-pager      # is it running?
sudo systemctl restart gunicorn                # restart the API
sudo journalctl -u gunicorn -n 100 --no-pager  # recent logs and errors
sudo nginx -t && sudo systemctl reload nginx   # check and reload nginx
```

Request errors are written to the gunicorn log (`journalctl`) even with `DEBUG` off. Lines such as `Unauthorized: /api/notification/unread-count/` are normal; they mean a client sent an expired or missing token.

## 6. Scheduled jobs and backups

Scheduled with cron (`crontab -l` as `pdg1`), kept for 14 days in `/home/pdg1/backups/`:

| Time | Job | File |
|---|---|---|
| 02:15 daily | Archive of the uploaded media folder | `media-YYYY-MM-DD.tar.gz` |
| 02:20 daily | PostgreSQL dump (custom format) | `db-YYYY-MM-DD.dump` |

`backup-db.sh` is a manual alternative that writes `pawdigree-YYYY-MM-DD.sql.gz`.

Restore (test on a copy first):
```bash
pg_restore -h localhost -U dbuser -d pawdigree --clean --if-exists ~/backups/db-YYYY-MM-DD.dump
tar -xzf ~/backups/media-YYYY-MM-DD.tar.gz -C /var/www/app/pawdigree-backend
```

Take a manual dump before risky changes such as migrations that remove data.

### Order expiry

Unpaid orders expire automatically. The systemd timer `pawdigree-expire-orders.timer` runs `pawdigree-expire-orders.service` every minute, and that service runs the Django command `python manage.py expire_overdue_orders`. This replaced an earlier cron job, which is why `~/expire_orders.log` is no longer written.

```bash
systemctl list-timers | grep pawdigree                     # last and next run
journalctl -u pawdigree-expire-orders -n 20 --no-pager     # recent output
sudo systemctl restart pawdigree-expire-orders.timer       # restart the schedule
```

If this timer stops, unpaid orders stay open and stock stays reserved, so check it after a server reboot or a failed deploy.

## 7. HTTPS certificates

One Let's Encrypt certificate (certificate name `dev.pawdigree.org`) covers all three domains. Certbot renews it automatically through `certbot.timer`, which runs twice a day and renews when less than 30 days remain. At the time of writing (8 Dec 2026) it expires on 7 March 2027.

```bash
sudo certbot certificates               # domains and expiry date
systemctl list-timers | grep certbot    # confirms the renewal timer is active
sudo certbot renew --dry-run            # test renewal without changing anything
```

`HTTPS_ENABLED=True` must be set in `.env` (it was switched on 8 Dec 2026, after the sites moved to HTTPS). Nginx sends `X-Forwarded-Proto`, and Django needs this flag to trust it, redirect to HTTPS and mark cookies secure.

## 8. Known issues and handover notes

- The `.env` comment says "local development" and a `PYTHON_VERSION` variable remains from an earlier Render deployment. Both are harmless and can be tidied.
- `settings.py` still contains Render hostnames (`pawdigree-bckd.onrender.com`).
- Swagger (`/` and `/api/docs/`) is public. Restrict it if the API should be private.
