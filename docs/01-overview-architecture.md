# Overview and Architecture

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

| App | What it does | URL prefix | Models |
|---|---|---|---|
| `accounts` | Users, roles, login and registration, Google sign-in, administrator accounts and their audit trail | `/api/auth/`<br>`/api/admin/` | EmailVerificationCode, AdminAuditLog |
| `admin_reports` | Platform-wide reports for administrators | `/api/platform-reports/` | SavedReport |
| `adoptions` | Pet adoption applications and their review | `/api/adoptions/` | AdoptionApplication, AdoptionInfoMessage |
| `audit` | Audit log of administrator actions | `/api/audit-logs/` | AuditLog |
| `bookings` | Service bookings, availability and administrator booking actions | `/api/bookings/` | Booking |
| `businesses` | Vendor businesses and their approval | `/api/businesses/` | Business, BusinessCategory, BusinessImage, BusinessDecision |
| `cart` | Shopping cart (including the guest cart) | `/api/cart/` | Cart, CartItem |
| `categories` | Marketplace categories | `/api/categories/` | Category |
| `common` | Shared permissions, middleware and the health-check view | - | - |
| `comparisons` | Item comparisons | `/api/comparisons/` | - |
| `countries` | Country phone codes | `/api/country-codes/` | - |
| `documents` | Documents uploaded for businesses and their review | `/api/documents/` | BusinessDocument, BusinessDocumentReview |
| `favourites` | Customers' saved items | `/api/favourites/` | Favourite |
| `marketplace` | Supporting app (see its models) | - | - |
| `messaging` | Conversations and messages between customers and vendors | `/api/conversations/`<br>`/api/vendor/conversations/` | Conversation, Message |
| `notification` | In-app notifications | `/api/notification/` | Notification |
| `orders` | Orders, vendor orders and refunds | `/api/orders/` | Order, VendorOrder, OrderItem, VendorOrderStatusEvent, RefundSettings, RefundRequest |
| `payments` | Payments, payment gateways (Pesapal and a sandbox) and payment refunds | `/api/payments/` | Payment, PaymentRefund, SavedPaymentPreference, BookingPayment |
| `pets` | Pet listings | `/api/pets/` | Pet, PetImage, PetSearchTerm |
| `private_documents` | Supporting app (see its models) | - | - |
| `products` | Product listings | `/api/products/` | Product, ProductImage |
| `reports` | Reports submitted by users | `/api/reports/` | Report |
| `reviews` | Reviews and vendor replies | `/api/reviews/`<br>`/api/vendor/reviews/` | Review, ReviewReply |
| `services` | Vendor services | `/api/services/` | Service, AvailabilitySlot |
| `transactions` | Vendor transactions and the vendor dashboard statistics | `/api/vendor/transactions/`<br>`/api/vendor/dashboard/` | - |
