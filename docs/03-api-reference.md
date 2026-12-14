# API Reference

This is an index of all 218 endpoints, grouped by area. For request and response fields, parameters and to try calls live, use Swagger at `/api/docs/`. The machine-readable schema is `docs/openapi.yml`.

## How to authenticate

1. Log in with the login endpoints under the `auth` group below. The response contains an access token and a refresh token.
2. Send the access token on every protected request: `Authorization: Bearer <access token>`.
3. Access tokens last 15 minutes. Use the refresh endpoint to get a new one; refresh tokens last 7 days and rotate each time they are used.
4. Guests use the cart with the `X-Cart-Token` header.

The **Auth** column means: *Public* needs no token, *Optional token* works with or without one, *Bearer token* needs a valid token. Which role may call an endpoint (customer, vendor, admin, system admin) is written in its description in Swagger.

## Areas

- [admin](#admin) (10)
- [admin-bookings](#admin-bookings) (2)
- [admin-reports](#admin-reports) (11)
- [adoptions](#adoptions) (6)
- [audit](#audit) (1)
- [auth](#auth) (22)
- [bookings](#bookings) (9)
- [businesses](#businesses) (20)
- [cart](#cart) (6)
- [categories](#categories) (7)
- [comparisons](#comparisons) (1)
- [country-codes](#country-codes) (1)
- [documents](#documents) (5)
- [favourites](#favourites) (8)
- [health](#health) (1)
- [messaging](#messaging) (6)
- [notifications](#notifications) (4)
- [orders](#orders) (8)
- [payments](#payments) (10)
- [pets](#pets) (21)
- [products](#products) (17)
- [reports](#reports) (5)
- [reviews](#reviews) (13)
- [services](#services) (20)
- [vendor-dashboard](#vendor-dashboard) (1)
- [vendor-transactions](#vendor-transactions) (3)

## admin

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/admin/administrators/` | List or create administrators | Bearer token |
| POST | `/api/admin/administrators/` | List or create administrators | Bearer token |
| GET | `/api/admin/administrators/{id}/` | Retrieve or update an administrator | Bearer token |
| PATCH | `/api/admin/administrators/{id}/` | Retrieve or update an administrator | Bearer token |
| POST | `/api/admin/administrators/{id}/activate/` | Activate an administrator | Bearer token |
| POST | `/api/admin/administrators/{id}/deactivate/` | Deactivate an administrator | Bearer token |
| GET | `/api/admin/users/` | List registered users | Bearer token |
| POST | `/api/admin/users/{user_id}/activate/` | Activate a customer or vendor account | Bearer token |
| POST | `/api/admin/users/{user_id}/deactivate/` | Deactivate a customer or vendor account | Bearer token |
| POST | `/api/admin/users/{user_id}/suspend/` | Suspend a customer or vendor account | Bearer token |

## admin-bookings

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/admin/bookings/` | List all platform bookings | Bearer token |
| PATCH | `/api/admin/bookings/{booking_id}/status/` | Update a booking status (administrator) | Bearer token |

## admin-reports

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/platform-reports/overview/` | Platform overview (admin) | Bearer token |
| GET | `/api/platform-reports/pet-sales/` | Pet sales report (admin) | Bearer token |
| GET | `/api/platform-reports/pets/` | Pets report (admin) | Bearer token |
| GET | `/api/platform-reports/product-sales/` | Product sales report (admin) | Bearer token |
| GET | `/api/platform-reports/saved/` | List saved reports (admin) | Bearer token |
| POST | `/api/platform-reports/saved/` | Generate and save a report (admin) | Bearer token |
| GET | `/api/platform-reports/saved/trash/` | List deleted reports that can still be restored (admin) | Bearer token |
| GET | `/api/platform-reports/saved/{id}/` | View or export a saved report (admin) | Bearer token |
| DELETE | `/api/platform-reports/saved/{id}/` | Move a saved report to the trash (admin) | Bearer token |
| POST | `/api/platform-reports/saved/{id}/restore/` | Restore a deleted saved report (admin) | Bearer token |
| GET | `/api/platform-reports/users/` | Users report (admin) | Bearer token |

## adoptions

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/adoptions/applications/` | Submit an adoption application | Bearer token |
| GET | `/api/adoptions/applications/vendor/` | List adoption applications for vendor pets | Bearer token |
| PATCH | `/api/adoptions/applications/{application_id}/decision/` | Approve or reject an adoption application | Bearer token |
| POST | `/api/adoptions/applications/{application_id}/reply/` | Reply to a request for more information | Bearer token |
| POST | `/api/adoptions/applications/{application_id}/request-info/` | Request more information from an applicant | Bearer token |
| GET | `/api/adoptions/my-applications/` | List the current customer's adoption applications | Bearer token |

## audit

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/audit-logs/` | List audit log entries (administrators) | Bearer token |

## auth

Accounts, login and registration

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/auth/admin/set-password/` | Set the password for a new administrator | Optional token |
| POST | `/api/auth/change-password/` | Change my password | Bearer token |
| GET | `/api/auth/current-user/` | auth_current_user_retrieve | Bearer token |
| POST | `/api/auth/google/vendor/` | Customer login with Google | Optional token |
| POST | `/api/auth/login/admin/` | Administrator login | Optional token |
| POST | `/api/auth/login/customer/` | Customer login | Optional token |
| POST | `/api/auth/login/google/` | Customer login with Google | Optional token |
| POST | `/api/auth/login/vendor/` | Vendor login | Optional token |
| POST | `/api/auth/logout/` | Logout | Bearer token |
| POST | `/api/auth/password-reset/confirm/` | auth_password_reset_confirm_create | Optional token |
| POST | `/api/auth/password-reset/confirm/{uidb64}/{token}/` | auth_password_reset_confirm_link | Optional token |
| POST | `/api/auth/password-reset/request/` | auth_password_reset_request_create | Optional token |
| GET | `/api/auth/profile/` | auth_profile_retrieve | Bearer token |
| PUT | `/api/auth/profile/` | auth_profile_update | Bearer token |
| PATCH | `/api/auth/profile/` | auth_profile_partial_update | Bearer token |
| POST | `/api/auth/register/customer/` | Register a customer | Optional token |
| POST | `/api/auth/register/vendor/` | Register a vendor | Optional token |
| POST | `/api/auth/set-password/` | Set a first password | Bearer token |
| POST | `/api/auth/token/refresh/` | auth_token_refresh_create | Public |
| GET | `/api/auth/username-available/` | Check whether a username is free | Optional token |
| POST | `/api/auth/verify-email/` | Verify an email address with a one-time code | Optional token |
| POST | `/api/auth/verify-email/resend/` | Send a new verification code | Optional token |

## bookings

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/bookings/` | Book a service | Bearer token |
| POST | `/api/bookings/bulk/` | Book several times of one service at once | Bearer token |
| GET | `/api/bookings/customer/` | List my bookings | Bearer token |
| GET | `/api/bookings/services/{service_id}/availability/` | Availability for a service over a date range | Optional token |
| GET | `/api/bookings/services/{service_id}/times/` | Free start times for a service on a date | Optional token |
| GET | `/api/bookings/vendor/` | List my bookings | Bearer token |
| PATCH | `/api/bookings/vendor/{booking_id}/status/` | Update the status of my booking | Bearer token |
| POST | `/api/bookings/{booking_id}/cancel/` | Cancel my booking | Bearer token |
| POST | `/api/bookings/{booking_id}/reschedule/` | Reschedule my booking | Bearer token |

## businesses

Vendor businesses

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/auth/businesses/register/` | Register a business | Bearer token |
| GET | `/api/businesses/` | businesses_list | Bearer token |
| POST | `/api/businesses/` | businesses_create | Bearer token |
| GET | `/api/businesses/admin/` | List vendor applications (administrators) | Bearer token |
| GET | `/api/businesses/admin/{id}/` | Review one vendor application (administrators) | Bearer token |
| POST | `/api/businesses/admin/{id}/decision/` | Decide on a vendor application (administrators) | Bearer token |
| GET | `/api/businesses/admin/{id}/decisions/` | Decision history for a business (administrators) | Bearer token |
| GET | `/api/businesses/public/` | List approved vendors | Optional token |
| GET | `/api/businesses/public/{id}/` | Get one approved vendor | Optional token |
| GET | `/api/businesses/public/{slug}/` | Get one approved vendor by slug | Optional token |
| GET | `/api/businesses/verification-status/` | Vendor verification status | Bearer token |
| POST | `/api/businesses/{business_id}/category-requests/` | businesses_category_requests_create | Bearer token |
| GET | `/api/businesses/{id}/` | businesses_retrieve | Bearer token |
| PUT | `/api/businesses/{id}/` | businesses_update | Bearer token |
| PATCH | `/api/businesses/{id}/` | businesses_partial_update | Bearer token |
| POST | `/api/businesses/{id}/appeal/` | Appeal a suspension | Bearer token |
| POST | `/api/businesses/{id}/reapply/` | Reapply after a rejection | Bearer token |
| POST | `/api/businesses/{id}/response/` | businesses_response_create | Bearer token |
| POST | `/api/businesses/{id}/submit/` | Submit a business for review | Bearer token |
| POST | `/api/businesses/{id}/withdraw/` | Withdraw a business from review | Bearer token |

## cart

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/cart/` | View my cart | Bearer token |
| DELETE | `/api/cart/` | Empty my cart | Bearer token |
| POST | `/api/cart/items/` | Add a product to my cart | Bearer token |
| PATCH | `/api/cart/items/{item_id}/` | Change the quantity of a cart line | Bearer token |
| DELETE | `/api/cart/items/{item_id}/` | Remove a line from my cart | Bearer token |
| POST | `/api/cart/merge/` | Merge my guest cart into my account | Bearer token |

## categories

Marketplace categories

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/categories/` | categories_list | Bearer token |
| POST | `/api/categories/` | categories_create | Bearer token |
| GET | `/api/categories/public/` | categories_public_list | Optional token |
| GET | `/api/categories/{id}/` | categories_retrieve | Bearer token |
| PUT | `/api/categories/{id}/` | categories_update | Bearer token |
| PATCH | `/api/categories/{id}/` | categories_partial_update | Bearer token |
| DELETE | `/api/categories/{id}/` | categories_destroy | Bearer token |

## comparisons

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/comparisons/` | comparisons_create | Optional token |

## country-codes

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/country-codes/` | country_codes_list | Optional token |

## documents

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/documents/` | Upload a business verification document | Bearer token |
| GET | `/api/documents/business/{business_id}/` | Retrieve a business's uploaded verification documents | Bearer token |
| GET | `/api/documents/{document_id}/download/` | Open a business verification document | Bearer token |
| POST | `/api/documents/{document_id}/resubmit/` | Resubmit a corrected business document | Bearer token |
| POST | `/api/documents/{document_id}/review/` | Review a business verification document | Bearer token |

## favourites

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/favourites/` | My favourite pets | Bearer token |
| GET | `/api/favourites/ids/` | Ids of my favourite pets | Bearer token |
| GET | `/api/favourites/products/` | My favourite products | Bearer token |
| GET | `/api/favourites/products/ids/` | Ids of my favourite products | Bearer token |
| PUT | `/api/favourites/products/{product_id}/` | Add a product to my favourites | Bearer token |
| DELETE | `/api/favourites/products/{product_id}/` | Remove a product from my favourites | Bearer token |
| PUT | `/api/favourites/{pet_id}/` | Add a pet to my favourites | Bearer token |
| DELETE | `/api/favourites/{pet_id}/` | Remove a pet from my favourites | Bearer token |

## health

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/health/` | Check that the API is awake | Optional token |

## messaging

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/conversations/` | conversations_list | Bearer token |
| POST | `/api/conversations/` | conversations_create | Bearer token |
| GET | `/api/conversations/{conversation_id}/messages/` | conversations_messages_list | Bearer token |
| POST | `/api/conversations/{conversation_id}/messages/` | conversations_messages_create | Bearer token |
| POST | `/api/conversations/{conversation_id}/read/` | Mark a conversation as read | Bearer token |
| GET | `/api/vendor/conversations/` | vendor_conversations_list | Bearer token |

## notifications

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/notification/` | List my notifications | Bearer token |
| POST | `/api/notification/mark-all-read/` | Mark my notifications as read | Bearer token |
| GET | `/api/notification/unread-count/` | Unread notification count | Bearer token |
| POST | `/api/notification/{id}/read/` | Mark one notification as read | Bearer token |

## orders

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/orders/admin/vendor-orders/` | orders_admin_vendor_orders_list | Bearer token |
| POST | `/api/orders/admin/vendor-orders/{id}/refund/` | Confirm a refund (admin) | Bearer token |
| PATCH | `/api/orders/admin/vendor-orders/{id}/status/` | Change the status of any vendor order (admin) | Bearer token |
| POST | `/api/orders/checkout/` | Check out my cart | Bearer token |
| GET | `/api/orders/my-orders/` | List my orders | Bearer token |
| GET | `/api/orders/my-orders/{id}/` | Retrieve my order details | Bearer token |
| GET | `/api/orders/vendor/` | List my orders | Bearer token |
| PATCH | `/api/orders/vendor/{id}/status/` | Change the status of my order | Bearer token |

## payments

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/payments/admin/` | All completed payments (administrators) | Bearer token |
| GET | `/api/payments/admin/refunds/` | List payments that need a refund (admin) | Bearer token |
| POST | `/api/payments/admin/refunds/{id}/mark-refunded/` | Record a refund (admin) | Bearer token |
| GET | `/api/payments/methods/` | Payment methods a customer can choose | Bearer token |
| GET | `/api/payments/mine/` | My completed payments | Bearer token |
| GET | `/api/payments/orders/{order_id}/` | payments_orders_retrieve | Bearer token |
| POST | `/api/payments/sandbox/simulate/` | Simulate a sandbox payment result (development only) | Bearer token |
| POST | `/api/payments/start/` | Start paying for an order | Bearer token |
| GET | `/api/payments/vendor/` | Completed payments for my products and pets (vendors) | Bearer token |
| POST | `/api/payments/webhook/` | Payment gateway webhook (called by the gateway, not the frontend) | Optional token |

## pets

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/pets/` | List or create pet listings | Bearer token |
| POST | `/api/pets/` | List or create pet listings | Bearer token |
| GET | `/api/pets/admin/` | List every pet listing (administrators) | Bearer token |
| POST | `/api/pets/admin/` | List every pet listing (administrators) | Bearer token |
| GET | `/api/pets/admin/businesses/` | pets_admin_businesses_list | Bearer token |
| GET | `/api/pets/admin/pending/` | List listings waiting for review (administrators) | Bearer token |
| GET | `/api/pets/admin/{id}/` | View any pet listing (administrators) | Bearer token |
| PUT | `/api/pets/admin/{id}/` | Edit any pet listing (administrators) | Bearer token |
| PATCH | `/api/pets/admin/{id}/` | Edit any pet listing (administrators) | Bearer token |
| DELETE | `/api/pets/admin/{id}/` | Remove a pet listing (administrators) | Bearer token |
| POST | `/api/pets/admin/{id}/approve/` | Approve a pet listing (administrators) | Bearer token |
| POST | `/api/pets/admin/{id}/reject/` | Reject a pet listing (administrators) | Bearer token |
| POST | `/api/pets/bulk-upload/` | Bulk upload pet listings (vendors) | Bearer token |
| GET | `/api/pets/bulk-upload/template/` | Download the bulk upload CSV template | Optional token |
| GET | `/api/pets/public/` | Browse pet listings | Optional token |
| GET | `/api/pets/public/locations/` | Towns that have pet listings | Optional token |
| GET | `/api/pets/public/{id}/` | View one pet listing | Optional token |
| GET | `/api/pets/trending-searches/` | Most searched pet terms | Optional token |
| DELETE | `/api/pets/{id}/` | Deactivate a pet listing | Bearer token |
| PUT | `/api/pets/{id}/edit/` | Edit a pet listing | Bearer token |
| PATCH | `/api/pets/{id}/edit/` | Edit a pet listing | Bearer token |

## products

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/products/` | products_list | Bearer token |
| POST | `/api/products/` | products_create | Bearer token |
| GET | `/api/products/admin/merchandise/products/` | Product sales and stock (administrators) | Bearer token |
| GET | `/api/products/admin/pending/` | List products waiting for review (administrators) | Bearer token |
| GET | `/api/products/admin/vendors/performance/` | Sales and stock by vendor (administrators) | Bearer token |
| POST | `/api/products/admin/{id}/approve/` | Approve a product (administrators) | Bearer token |
| POST | `/api/products/admin/{id}/reject/` | Reject a product (administrators) | Bearer token |
| POST | `/api/products/bulk-upload/` | Bulk upload merchandise (vendors) | Bearer token |
| GET | `/api/products/bulk-upload/template/` | Download the merchandise bulk upload CSV template | Optional token |
| GET | `/api/products/public/` | products_public_list | Optional token |
| GET | `/api/products/public/{id}/` | products_public_retrieve | Optional token |
| GET | `/api/products/{id}/` | products_retrieve | Bearer token |
| PUT | `/api/products/{id}/` | products_update | Bearer token |
| PATCH | `/api/products/{id}/` | products_partial_update | Bearer token |
| DELETE | `/api/products/{id}/` | products_destroy | Bearer token |
| POST | `/api/products/{product_pk}/images/` | products_images_create | Bearer token |
| DELETE | `/api/products/{product_pk}/images/{id}/` | products_images_destroy | Bearer token |

## reports

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/reports/` | Submit a report | Bearer token |
| GET | `/api/reports/admin/` | Report queue (administrators) | Bearer token |
| GET | `/api/reports/admin/{id}/` | One report (administrators) | Bearer token |
| POST | `/api/reports/admin/{id}/remove/` | Remove the reported item (administrators) | Bearer token |
| PATCH | `/api/reports/admin/{id}/status/` | Dismiss a report (administrators) | Bearer token |

## reviews

| Method | Path | What it does | Auth |
|---|---|---|---|
| POST | `/api/reviews/` | Write a review (customers) | Bearer token |
| GET | `/api/reviews/can-review/` | Can I review this? | Bearer token |
| GET | `/api/reviews/mine/` | My reviews | Bearer token |
| DELETE | `/api/reviews/replies/{id}/` | Delete a reply (author or admin) | Bearer token |
| GET | `/api/reviews/vendor/` | Reviews across my businesses (vendors) | Bearer token |
| GET | `/api/reviews/{id}/` | Edit or delete my review | Bearer token |
| PATCH | `/api/reviews/{id}/` | Edit or delete my review | Bearer token |
| DELETE | `/api/reviews/{id}/` | Edit or delete my review | Bearer token |
| GET | `/api/reviews/{id}/replies/` | Replies under a review (public) | Optional token |
| POST | `/api/reviews/{id}/replies/` | Reply to a review (vendors only) | Bearer token |
| PATCH | `/api/reviews/{id}/visibility/` | Hide or restore a review (administrators) | Bearer token |
| GET | `/api/reviews/{kind}/{id}/` | Reviews of one item (public) | Optional token |
| GET | `/api/vendor/reviews/` | Reviews across my businesses (vendors) | Bearer token |

## services

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/services/` | List my services | Bearer token |
| POST | `/api/services/` | Add a service | Bearer token |
| GET | `/api/services/admin/` | List services by review status (administrators) | Bearer token |
| POST | `/api/services/admin/create/` | Create a service for a business (administrators) | Bearer token |
| GET | `/api/services/admin/pending/` | List services waiting for review (administrators) | Bearer token |
| POST | `/api/services/admin/{id}/approve/` | Approve a service (administrators) | Bearer token |
| POST | `/api/services/admin/{id}/reject/` | Reject a service (administrators) | Bearer token |
| POST | `/api/services/bulk-upload/` | Bulk upload services (vendors) | Bearer token |
| GET | `/api/services/bulk-upload/template/` | Download the services bulk upload CSV template | Optional token |
| GET | `/api/services/public/` | Browse available pet services | Optional token |
| GET | `/api/services/public/{id}/` | View public service details | Optional token |
| GET | `/api/services/{id}/` | View one of my services | Bearer token |
| PUT | `/api/services/{id}/` | Edit a service | Bearer token |
| PATCH | `/api/services/{id}/` | Edit a service | Bearer token |
| DELETE | `/api/services/{id}/` | Remove a service | Bearer token |
| GET | `/api/services/{service_id}/availability/` | Weekly availability calendar for a service | Bearer token |
| GET | `/api/services/{service_id}/slots/` | List a service's time slots | Bearer token |
| POST | `/api/services/{service_id}/slots/` | Add a time slot | Bearer token |
| DELETE | `/api/services/{service_id}/slots/{id}/` | Remove a time slot | Bearer token |
| GET | `/api/services/{service_id}/weekly-hours/` | Weekly opening hours of a service | Optional token |

## vendor-dashboard

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/vendor/dashboard/stats/` | Vendor dashboard statistics | Bearer token |

## vendor-transactions

| Method | Path | What it does | Auth |
|---|---|---|---|
| GET | `/api/vendor/transactions/bookings/` | List my service bookings | Bearer token |
| GET | `/api/vendor/transactions/orders/` | List my merchandise orders | Bearer token |
| GET | `/api/vendor/transactions/pet-sales/` | List my pet sales | Bearer token |
