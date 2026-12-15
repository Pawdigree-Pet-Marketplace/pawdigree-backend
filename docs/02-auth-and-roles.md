# Authentication and Roles

This document explains who can do what in the Pawdigree backend and how people sign in. `01-overview-architecture.md` gives the short version (roles, token lifetimes). `03-api-reference.md` lists every endpoint with the roles allowed to call it, in its **Who can call it** column. This file explains the rules behind that column.

## 1. Roles and accounts

| Role | How the account is created |
|---|---|
| `CUSTOMER` | `POST /api/auth/register/customer/`, or Google sign-in at `POST /api/auth/login/google/` (a customer account is created on first use) |
| `VENDOR` | `POST /api/auth/register/vendor/` |
| `ADMIN` | Created by a `SYSTEM_ADMIN` with `POST /api/admin/administrators/`. The new administrator is emailed a link to set a password (section 7) |
| `SYSTEM_ADMIN` | The first one is created on the server with `python manage.py create_system_admin`, which reads `SYSTEM_ADMIN_EMAIL` and `SYSTEM_ADMIN_PASSWORD` from the environment (see `05-deployment.md`) |

"Admin" in the API means the `ADMIN` role (platform administrator). A `SYSTEM_ADMIN` can do everything an `ADMIN` can, plus the actions in section 2.

**One email, one account per role.** The same email address can be registered once as a customer and once as a vendor. The database enforces this with a unique constraint on the email (case-insensitive) together with the role. This is why each role has its own login endpoint (section 4).

Every account also has a `status`: `active`, `deactivated` or `suspended` (section 6).

**Vendor approval.** A vendor account also has an `approved` flag. It is not set by hand. It is recalculated whenever an administrator decides on one of the vendor's businesses (`POST /api/businesses/admin/{id}/decision/`, whose response includes `vendor_approved`). A vendor is approved while at least one of their businesses is both approved and active. A rejected vendor can reapply. The permission classes in section 3 do not read this flag.

Suspending a *business* in that decision endpoint (actions `suspend` and `reapprove`) is separate from suspending a *user account* (section 6). A business decision changes the business's verification status, not whether its owner can log in.

## 2. Admin and System Admin

Admin endpoints accept both roles. They are marked **Admin, System Admin** in `03-api-reference.md`.

These endpoints accept only a `SYSTEM_ADMIN`. They are marked **System Admin** in `03-api-reference.md`:

| Endpoint | Purpose |
|---|---|
| `GET`, `POST /api/admin/administrators/` | List or create administrators |
| `GET`, `PATCH /api/admin/administrators/{id}/` | Retrieve or update an administrator |
| `POST /api/admin/administrators/{id}/activate/` | Activate an administrator |
| `POST /api/admin/administrators/{id}/deactivate/` | Deactivate an administrator |
| `GET /api/admin/users/` | List registered users |
| `POST /api/admin/users/{user_id}/activate/` | Activate a customer or vendor account |
| `POST /api/admin/users/{user_id}/deactivate/` | Deactivate a customer or vendor account |
| `POST /api/admin/users/{user_id}/suspend/` | Suspend a customer or vendor account (the request must include a `reason`: not blank once trimmed, at most 1000 characters) |

The administrator endpoints only see `ADMIN` accounts. The activate, deactivate and suspend endpoints for users only work on customer and vendor accounts that are not Django superusers; any other id returns 404 "User not found."

## 3. Permission classes

Most views declare one of these classes. The shared ones live in `common/permissions.py`.

| Class | Lets through |
|---|---|
| `AllowAny` | Anyone, with or without a token |
| `IsAuthenticated` | Any logged-in user |
| `IsCustomer` | Role `CUSTOMER` |
| `IsVendor` | Role `VENDOR` |
| `IsAdmin` | Role `ADMIN` or `SYSTEM_ADMIN`, or a Django superuser |
| `IsSystemAdminRoleOnly` | Role `SYSTEM_ADMIN` only. Used by the endpoints in section 2 |

Classes can be combined. `IsCustomer | IsVendor` lets in either role, and a list such as `(IsAuthenticated, IsCustomer)` requires every class to pass.

Some apps have their own rules:

| Class | Rule |
|---|---|
| `CategoryPermission` | Anyone can read. Only `ADMIN` or `SYSTEM_ADMIN` can write. Inactive categories are hidden from everyone else |
| `ProductPermission` | Anyone can read. `VENDOR`, `ADMIN` or `SYSTEM_ADMIN` can write. Admins see every product, a vendor sees only the products of their own businesses, everyone else sees public products |
| `IsCustomerOrGuest` | The cart is for guests and customers. A logged-in vendor or admin is refused with "Only customers and guests can use the cart." |
| `IsSupportRequester` | Customers and vendors whose account is active (`is_active` and `status` both active) |
| `IsSupportAdmin` | Admins and system admins whose account is active, with the same two checks |

Reviews replies are decided in the view: reading `GET /api/reviews/{id}/replies/` is public and ignores any token (an expired token cannot break the page), and posting a reply needs a `VENDOR`.

A Django superuser passes `IsAdmin`. It does not pass the checks that read the role directly: `IsSystemAdminRoleOnly`, `CategoryPermission`, `ProductPermission` and the two support classes.

`IsSystemAdmin` and `IsAdminOrReadOnly` are defined in `common/permissions.py` but no view uses them at the moment.

## 4. Signing in

Each role signs in at its own endpoint. All of them return an access token and a refresh token.

| Who | Endpoint |
|---|---|
| Customer | `POST /api/auth/login/customer/` |
| Customer, with Google | `POST /api/auth/login/google/` |
| Vendor | `POST /api/auth/login/vendor/` |
| Vendor, with Google | `POST /api/auth/google/vendor/` |
| Admin or System Admin | `POST /api/auth/login/admin/` |

- Google sign-in takes a Google ID token and verifies it.
- Customer and vendor logins ask for an emailed code when the account's email is not verified yet (see *Email verification* below). Administrator login has no verification step.
- The administrator login response includes the account's `role`, so the admin portal can tell an Admin from a System Admin.
- Login and Google sign-in are limited to 10 requests per minute (section 9).

Send the access token on protected requests: `Authorization: Bearer <access token>`.

### Email verification

Customers and vendors whose email is not verified yet are sent a one-time code by email when they log in. Google sign-in marks the email as verified automatically, and administrators are not asked for a code. The login response gives the client a `verification_token`, and the client sends it back with the code:

```json
POST /api/auth/verify-email/
{ "verification_token": "<from the login response>", "code": "<emailed code>" }
```

On success the email is marked verified and the response contains `access` and `refresh` tokens. The code is valid for 10 minutes. The endpoint is public: the verification token is the credential.

| Problem | Response |
|---|---|
| Token invalid or expired | 400, error on `verification_token`: "Your session has expired. Please log in again." |
| Code wrong or expired | 400, error on `code`: "Invalid or expired verification code." |

`POST /api/auth/verify-email/resend/` takes the same `verification_token` and emails a new code, replacing the current one. A new code can be requested once every 60 seconds, and the endpoint is also limited to 5 requests per minute (section 9).

Other account endpoints under `/api/auth/`:

| Endpoint | Purpose |
|---|---|
| `GET /api/auth/current-user/` | Details of the logged-in user (any role) |
| `GET`, `PUT`, `PATCH /api/auth/profile/` | A customer's own profile (customers only) |
| `GET /api/auth/username-available/` | Check whether a username is free |
| `POST /api/auth/verify-email/` | Verify an email address with a one-time code |
| `POST /api/auth/verify-email/resend/` | Send a new verification code |

## 5. Sessions

| Setting | Value |
|---|---|
| Access token lifetime | 15 minutes |
| Refresh token lifetime | 7 days |
| Refresh tokens | Rotate on every use; the old one is blacklisted |
| Session limit | 30 days after the actual login, however often the token has been refreshed |

To get a new access token:

```json
POST /api/auth/token/refresh/
{ "refresh": "<refresh token>" }
```

Every sign-in path (customer, vendor, administrator, Google and email verification) issues tokens that carry this limit. The 30-day limit works like this: the login time is stored inside the refresh token (the `session_started` claim) and is copied to every new token when it rotates. When a refresh token is used more than 30 days after the login, the refresh is refused with 401 ("Your session has ended. Please log in again.") and the user has to sign in again. A revoked, expired or already-used refresh token is also refused with 401.

To log out, send the refresh token you want to end:

```json
POST /api/auth/logout/
{ "refresh": "<refresh token>" }
```

The caller must be logged in. The refresh token is blacklisted and the response is "Successfully logged out." An invalid or expired refresh token returns 400 ("Invalid or expired refresh token."). Logging out ends that one session only: the access token already issued stays valid until it expires (15 minutes).

## 6. Account status

| `status` | `is_active` | Meaning |
|---|---|---|
| `active` | true | Normal account |
| `deactivated` | false | Switched off by a System Admin |
| `suspended` | false | Switched off by a System Admin, with a reason (customers and vendors only) |

`status` and `is_active` are changed together, in one place (`accounts/services.py`). When an account is deactivated or suspended:

- it cannot log in;
- its refresh tokens are revoked;
- access tokens issued earlier are rejected.

Rules enforced by the service layer, so no endpoint can bypass them:

- You cannot change your own account status.
- The last active `SYSTEM_ADMIN` cannot be deactivated.
- A request that changes nothing (for example, activating an active account) returns the account and is not recorded.

Each change is written to the audit log. Administrator changes use the `AdminAuditLog` actions `ADMIN_ACTIVATED` and `ADMIN_DEACTIVATED` (account creation is recorded as `ADMIN_CREATED` and `SYSTEM_ADMIN_CREATED`). Customer and vendor changes use the actions `user.activated`, `user.deactivated` and `user.suspended`.

## 7. Administrator invitations

A `SYSTEM_ADMIN` creates an administrator with `POST /api/admin/administrators/`. The administrator never receives a password. Instead:

1. The system emails a link to `<ADMIN_PORTAL_URL>/set-password/?token=<token>`.
2. The admin portal sends the token and the new password to `POST /api/auth/admin/set-password/`:

```json
{
  "token": "<token from the link>",
  "new_password": "...",
  "confirm_password": "..."
}
```

3. On success the response says the password is set. The administrator then signs in at `POST /api/auth/login/admin/`.

The rules for the link:

- It is signed, valid for 3 days, and works only while the account has no usable password. After the password is set the link stops working.
- It does not work for a deactivated account.
- An invalid or expired link returns 400, with the error on the `token` field.
- The new password must be at least 8 characters, must match `confirm_password` and must pass Django's password validators.
- The endpoint is public (the token is the credential) and is limited to 10 requests per hour.

If the invitation email cannot be sent, the error is written to the server log. It is not returned to the caller.

## 8. Passwords

| Endpoint | Who | Purpose |
|---|---|---|
| `POST /api/auth/change-password/` | Logged in | Change my password |
| `POST /api/auth/set-password/` | Logged in | Set a first password |
| `POST /api/auth/password-reset/request/` | Anyone | Request a password reset |
| `POST /api/auth/password-reset/confirm/` | Anyone | Reset a password |
| `POST /api/auth/password-reset/confirm/{uidb64}/{token}/` | Anyone | Reset a password using the emailed link |
| `POST /api/auth/admin/set-password/` | Anyone with an invitation token | Set an administrator's first password (section 7) |

Request fields are in Swagger (`/api/docs/`).

## 9. Rate limits

Each limit is a named scope in `REST_FRAMEWORK['DEFAULT_THROTTLE_RATES']` in `pawdigree/settings.py`. A view uses a scope through its `throttle_scope`.

| Scope | Limit |
|---|---|
| `login` | 10 per minute |
| `verification` | 10 per minute |
| `verification_resend` | 5 per minute |
| `password_reset` | 5 per hour |
| `password_reset_confirm` | 10 per hour |
| `change_password` | 10 per hour |
| `admin_set_password` | 10 per hour |
| `username_check` | 30 per minute |
| `report_submission` | 5 per minute |

Counters are shared by all workers: they use the database cache, or Redis when `REDIS_URL` is set. The server reads the client address through `NUM_PROXIES` (default 2).
