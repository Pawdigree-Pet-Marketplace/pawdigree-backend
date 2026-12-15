# API Reference

This is an index of all 264 endpoints, grouped by area. For request and response fields, parameters and to try calls live, use Swagger at `/api/docs/`. The machine-readable schema is `docs/openapi.yml`.

## How to authenticate

1. Log in with the login endpoints under the `auth` group below. The response contains an access token and a refresh token.
2. Send the access token on every protected request: `Authorization: Bearer <access token>`.
3. Access tokens last 15 minutes. Use the refresh endpoint to get a new one; refresh tokens last 7 days and rotate each time they are used.
4. Guests use the cart with the `X-Cart-Token` header.

The **Auth** column means: *Public* needs no token, *Optional token* works with or without one, *Bearer token* needs a valid token. The **Who can call it** column lists the roles the endpoint accepts, read from the view's permission classes. *Admin* endpoints also accept System Admin, and a Django superuser passes the `IsAdmin` check but not the checks that read the role directly (see `02-auth-and-roles.md`). Where an endpoint treats reading and writing differently, the column describes the method shown in that row.

## Areas

- [admin](#admin) (16)
- [admin-bookings](#admin-bookings) (2)
- [admin-reports](#admin-reports) (11)
- [adoptions](#adoptions) (6)
- [audit](#audit) (1)
- [auth](#auth) (22)
- [bookings](#bookings) (11)
- [businesses](#businesses) (22)
- [cart](#cart) (6)
- [categories](#categories) (7)
- [comparisons](#comparisons) (1)
- [country-codes](#country-codes) (1)
- [documents](#documents) (5)
- [favourites](#favourites) (8)
- [health](#health) (1)
- [messaging](#messaging) (6)
- [notifications](#notifications) (4)
- [orders](#orders) (16)
- [payments](#payments) (16)
- [pets](#pets) (21)
- [products](#products) (17)
- [reports](#reports) (5)
- [reviews](#reviews) (13)
- [services](#services) (20)
- [support](#support) (5)
- [vendor-dashboard](#vendor-dashboard) (1)
- [vendor-transactions](#vendor-transactions) (3)
- [wallet](#wallet) (17)

## admin

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/admin/administrators/` | List or create administrators | Bearer token | System Admin |
| POST | `/api/admin/administrators/` | List or create administrators | Bearer token | System Admin |
| GET | `/api/admin/administrators/{id}/` | Retrieve or update an administrator | Bearer token | System Admin |
| PATCH | `/api/admin/administrators/{id}/` | Retrieve or update an administrator | Bearer token | System Admin |
| POST | `/api/admin/administrators/{id}/activate/` | Activate an administrator | Bearer token | System Admin |
| POST | `/api/admin/administrators/{id}/deactivate/` | Deactivate an administrator | Bearer token | System Admin |
| GET | `/api/admin/support/requests/` | admin_support_requests_list | Bearer token | Admin, System Admin |
| GET | `/api/admin/support/requests/{request_id}/` | admin_support_requests_retrieve | Bearer token | Admin, System Admin |
| PATCH | `/api/admin/support/requests/{request_id}/assignment/` | admin_support_requests_assignment_partial_update | Bearer token | Admin, System Admin |
| GET | `/api/admin/support/requests/{request_id}/messages/` | admin_support_requests_messages_list | Bearer token | Admin, System Admin |
| POST | `/api/admin/support/requests/{request_id}/messages/` | admin_support_requests_messages_create | Bearer token | Admin, System Admin |
| PATCH | `/api/admin/support/requests/{request_id}/status/` | admin_support_requests_status_partial_update | Bearer token | Admin, System Admin |
| GET | `/api/admin/users/` | List registered users | Bearer token | System Admin |
| POST | `/api/admin/users/{user_id}/activate/` | Activate a customer or vendor account | Bearer token | System Admin |
| POST | `/api/admin/users/{user_id}/deactivate/` | Deactivate a customer or vendor account | Bearer token | System Admin |
| POST | `/api/admin/users/{user_id}/suspend/` | Suspend a customer or vendor account | Bearer token | System Admin |

## admin-bookings

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/admin/bookings/` | List all platform bookings | Bearer token | Admin, System Admin |
| PATCH | `/api/admin/bookings/{booking_id}/status/` | Update a booking status (administrator) | Bearer token | Admin, System Admin |

## admin-reports

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/platform-reports/overview/` | Platform overview (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/pet-sales/` | Pet sales report (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/pets/` | Pets report (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/product-sales/` | Product sales report (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/saved/` | List saved reports (admin) | Bearer token | Admin, System Admin |
| POST | `/api/platform-reports/saved/` | Generate and save a report (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/saved/trash/` | List deleted reports that can still be restored (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/saved/{id}/` | View or export a saved report (admin) | Bearer token | Admin, System Admin |
| DELETE | `/api/platform-reports/saved/{id}/` | Move a saved report to the trash (admin) | Bearer token | Admin, System Admin |
| POST | `/api/platform-reports/saved/{id}/restore/` | Restore a deleted saved report (admin) | Bearer token | Admin, System Admin |
| GET | `/api/platform-reports/users/` | Users report (admin) | Bearer token | Admin, System Admin |

## adoptions

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/adoptions/applications/` | Submit an adoption application | Bearer token | Customer |
| GET | `/api/adoptions/applications/vendor/` | List adoption applications for vendor pets | Bearer token | Vendor, Admin, System Admin |
| PATCH | `/api/adoptions/applications/{application_id}/decision/` | Approve or reject an adoption application | Bearer token | Vendor, Admin, System Admin |
| POST | `/api/adoptions/applications/{application_id}/reply/` | Reply to a request for more information | Bearer token | Customer |
| POST | `/api/adoptions/applications/{application_id}/request-info/` | Request more information from an applicant | Bearer token | Vendor |
| GET | `/api/adoptions/my-applications/` | List the current customer's adoption applications | Bearer token | Customer |

## audit

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/audit-logs/` | List audit log entries (administrators) | Bearer token | Admin, System Admin |

## auth

Accounts, login and registration

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/auth/admin/set-password/` | Set the password for a new administrator | Optional token | Anyone |
| POST | `/api/auth/change-password/` | Change my password | Bearer token | Any logged-in user |
| GET | `/api/auth/current-user/` | Get the logged-in user's details | Bearer token | Any logged-in user |
| POST | `/api/auth/google/vendor/` | Vendor login with Google | Optional token | Anyone |
| POST | `/api/auth/login/admin/` | Administrator login | Optional token | Anyone |
| POST | `/api/auth/login/customer/` | Customer login | Optional token | Anyone |
| POST | `/api/auth/login/google/` | Customer login with Google | Optional token | Anyone |
| POST | `/api/auth/login/vendor/` | Vendor login | Optional token | Anyone |
| POST | `/api/auth/logout/` | Logout | Bearer token | Any logged-in user |
| POST | `/api/auth/password-reset/confirm/` | Reset a password | Optional token | Anyone |
| POST | `/api/auth/password-reset/confirm/{uidb64}/{token}/` | Reset a password using the emailed link | Optional token | Anyone |
| POST | `/api/auth/password-reset/request/` | Request a password reset | Optional token | Anyone |
| GET | `/api/auth/profile/` | View or update the customer's own profile | Bearer token | Customer |
| PUT | `/api/auth/profile/` | View or update the customer's own profile | Bearer token | Customer |
| PATCH | `/api/auth/profile/` | View or update the customer's own profile | Bearer token | Customer |
| POST | `/api/auth/register/customer/` | Register a customer | Optional token | Anyone |
| POST | `/api/auth/register/vendor/` | Register a vendor | Optional token | Anyone |
| POST | `/api/auth/set-password/` | Set a first password | Bearer token | Any logged-in user |
| POST | `/api/auth/token/refresh/` | Refresh the access token | Public | Anyone |
| GET | `/api/auth/username-available/` | Check whether a username is free | Optional token | Anyone |
| POST | `/api/auth/verify-email/` | Verify an email address with a one-time code | Optional token | Anyone |
| POST | `/api/auth/verify-email/resend/` | Send a new verification code | Optional token | Anyone |

## bookings

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/bookings/` | Book a service | Bearer token | Customer |
| POST | `/api/bookings/bulk/` | Book several times of one service at once | Bearer token | Customer |
| GET | `/api/bookings/customer/` | List my bookings | Bearer token | Customer |
| GET | `/api/bookings/services/{service_id}/availability/` | Availability for a service over a date range | Optional token | Anyone |
| GET | `/api/bookings/services/{service_id}/times/` | Free start times for a service on a date | Optional token | Anyone |
| GET | `/api/bookings/vendor/` | List my bookings | Bearer token | Vendor |
| PATCH | `/api/bookings/vendor/{booking_id}/status/` | Update the status of my booking | Bearer token | Vendor |
| POST | `/api/bookings/{booking_id}/cancel/` | Cancel my booking | Bearer token | Customer |
| POST | `/api/bookings/{booking_id}/pay/` | Start paying for an accepted online booking | Bearer token | Customer |
| GET | `/api/bookings/{booking_id}/payment/` | The latest payment for one of my bookings | Bearer token | Customer |
| POST | `/api/bookings/{booking_id}/reschedule/` | Reschedule my booking | Bearer token | Customer |

## businesses

Vendor businesses

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/auth/businesses/register/` | Register a business | Bearer token | Vendor |
| GET | `/api/businesses/` | businesses_list | Bearer token | Vendor |
| POST | `/api/businesses/` | businesses_create | Bearer token | Vendor |
| GET | `/api/businesses/admin/` | List vendor applications (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/businesses/admin/{id}/` | Review one vendor application (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/businesses/admin/{id}/decision/` | Decide on a vendor application (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/businesses/admin/{id}/decisions/` | Decision history for a business (administrators) | Bearer token | Admin, System Admin |
| PATCH | `/api/businesses/admin/{id}/status/` | Activate or deactivate a business (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/businesses/public/` | List approved vendors | Optional token | Anyone |
| GET | `/api/businesses/public/{id}/` | Get one approved vendor | Optional token | Anyone |
| GET | `/api/businesses/public/{slug}/` | Get one approved vendor by slug | Optional token | Anyone |
| GET | `/api/businesses/verification-status/` | Vendor verification status | Bearer token | Vendor |
| POST | `/api/businesses/{business_id}/category-requests/` | businesses_category_requests_create | Bearer token | Vendor |
| GET | `/api/businesses/{id}/` | businesses_retrieve | Bearer token | Vendor |
| PUT | `/api/businesses/{id}/` | businesses_update | Bearer token | Vendor |
| PATCH | `/api/businesses/{id}/` | businesses_partial_update | Bearer token | Vendor |
| POST | `/api/businesses/{id}/appeal/` | Appeal a suspension | Bearer token | Vendor |
| POST | `/api/businesses/{id}/reapply/` | Reapply after a rejection | Bearer token | Vendor |
| POST | `/api/businesses/{id}/response/` | businesses_response_create | Bearer token | Vendor |
| PATCH | `/api/businesses/{id}/status/` | Activate or deactivate your business | Bearer token | Vendor |
| POST | `/api/businesses/{id}/submit/` | Submit a business for review | Bearer token | Vendor |
| POST | `/api/businesses/{id}/withdraw/` | Withdraw a business from review | Bearer token | Vendor |

## cart

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/cart/` | View my cart | Bearer token | Guest, Customer |
| DELETE | `/api/cart/` | Empty my cart | Bearer token | Guest, Customer |
| POST | `/api/cart/items/` | Add a product to my cart | Bearer token | Guest, Customer |
| PATCH | `/api/cart/items/{item_id}/` | Change the quantity of a cart line | Bearer token | Guest, Customer |
| DELETE | `/api/cart/items/{item_id}/` | Remove a line from my cart | Bearer token | Guest, Customer |
| POST | `/api/cart/merge/` | Merge my guest cart into my account | Bearer token | Customer |

## categories

Marketplace categories

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/categories/` | categories_list | Bearer token | Anyone |
| POST | `/api/categories/` | categories_create | Bearer token | Admin, System Admin |
| GET | `/api/categories/public/` | categories_public_list | Optional token | Anyone |
| GET | `/api/categories/{id}/` | categories_retrieve | Bearer token | Anyone |
| PUT | `/api/categories/{id}/` | categories_update | Bearer token | Admin, System Admin |
| PATCH | `/api/categories/{id}/` | categories_partial_update | Bearer token | Admin, System Admin |
| DELETE | `/api/categories/{id}/` | categories_destroy | Bearer token | Admin, System Admin |

## comparisons

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/comparisons/` | comparisons_create | Optional token | Anyone |

## country-codes

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/country-codes/` | country_codes_list | Optional token | Anyone |

## documents

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/documents/` | Upload a business verification document | Bearer token | Vendor |
| GET | `/api/documents/business/{business_id}/` | Retrieve a business's uploaded verification documents | Bearer token | Vendor |
| GET | `/api/documents/{document_id}/download/` | Open or download a business verification document | Bearer token | Vendor, Admin, System Admin |
| POST | `/api/documents/{document_id}/resubmit/` | Replace a business document | Bearer token | Vendor |
| POST | `/api/documents/{document_id}/review/` | Review a business verification document | Bearer token | Admin, System Admin |

## favourites

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/favourites/` | My favourite pets | Bearer token | Customer |
| GET | `/api/favourites/ids/` | Ids of my favourite pets | Bearer token | Customer |
| GET | `/api/favourites/products/` | My favourite products | Bearer token | Customer |
| GET | `/api/favourites/products/ids/` | Ids of my favourite products | Bearer token | Customer |
| PUT | `/api/favourites/products/{product_id}/` | Add a product to my favourites | Bearer token | Customer |
| DELETE | `/api/favourites/products/{product_id}/` | Remove a product from my favourites | Bearer token | Customer |
| PUT | `/api/favourites/{pet_id}/` | Add a pet to my favourites | Bearer token | Customer |
| DELETE | `/api/favourites/{pet_id}/` | Remove a pet from my favourites | Bearer token | Customer |

## health

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/health/` | Check that the API is awake | Optional token | Anyone |

## messaging

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/conversations/` | conversations_list | Bearer token | Customer |
| POST | `/api/conversations/` | conversations_create | Bearer token | Customer |
| GET | `/api/conversations/{conversation_id}/messages/` | conversations_messages_list | Bearer token | Customer, Vendor |
| POST | `/api/conversations/{conversation_id}/messages/` | conversations_messages_create | Bearer token | Customer, Vendor |
| POST | `/api/conversations/{conversation_id}/read/` | Mark a conversation as read | Bearer token | Customer, Vendor |
| GET | `/api/vendor/conversations/` | vendor_conversations_list | Bearer token | Vendor |

## notifications

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/notification/` | List my notifications | Bearer token | Any logged-in user |
| POST | `/api/notification/mark-all-read/` | Mark my notifications as read | Bearer token | Any logged-in user |
| GET | `/api/notification/unread-count/` | Unread notification count | Bearer token | Any logged-in user |
| POST | `/api/notification/{id}/read/` | Mark one notification as read | Bearer token | Any logged-in user |

## orders

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/orders/admin/refund-requests/` | List refund requests (admin) | Bearer token | Admin, System Admin |
| GET | `/api/orders/admin/refund-requests/{id}/` | Retrieve a refund request (admin) | Bearer token | Admin, System Admin |
| POST | `/api/orders/admin/refund-requests/{id}/approve/` | Approve a refund request (admin) | Bearer token | Admin, System Admin |
| POST | `/api/orders/admin/refund-requests/{id}/process/` | Record that a refund was paid back (admin) | Bearer token | Admin, System Admin |
| POST | `/api/orders/admin/refund-requests/{id}/reject/` | Reject a refund request (admin) | Bearer token | Admin, System Admin |
| GET | `/api/orders/admin/vendor-orders/` | orders_admin_vendor_orders_list | Bearer token | Admin, System Admin |
| POST | `/api/orders/admin/vendor-orders/{id}/refund/` | Confirm a refund (admin) | Bearer token | Admin, System Admin |
| PATCH | `/api/orders/admin/vendor-orders/{id}/status/` | Change the status of any vendor order (admin) | Bearer token | Admin, System Admin |
| POST | `/api/orders/checkout/` | Check out my cart | Bearer token | Customer |
| GET | `/api/orders/my-orders/` | List my orders | Bearer token | Customer |
| GET | `/api/orders/my-orders/{id}/` | Retrieve my order details | Bearer token | Customer |
| GET | `/api/orders/refund-requests/` | List my refund requests | Bearer token | Customer |
| POST | `/api/orders/refund-requests/` | Ask for a refund on a delivered order | Bearer token | Customer |
| GET | `/api/orders/refund-requests/{id}/` | Retrieve one of my refund requests | Bearer token | Customer |
| GET | `/api/orders/vendor/` | List my orders | Bearer token | Vendor |
| PATCH | `/api/orders/vendor/{id}/status/` | Change the status of my order | Bearer token | Vendor |

## payments

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/payments/admin/` | All completed payments (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/payments/admin/refunds/` | List payments that need a refund (admin) | Bearer token | Admin, System Admin |
| POST | `/api/payments/admin/refunds/{id}/mark-refunded/` | Record a refund (admin) | Bearer token | Admin, System Admin |
| GET | `/api/payments/methods/` | Payment methods a customer can choose | Bearer token | Any logged-in user |
| GET | `/api/payments/mine/` | My completed payments | Bearer token | Customer |
| GET | `/api/payments/orders/{order_id}/` | payments_orders_retrieve | Bearer token | Any logged-in user |
| POST | `/api/payments/sandbox/simulate/` | Simulate a sandbox payment result (development only) | Bearer token | Any logged-in user |
| GET | `/api/payments/saved/` | payments_saved_list | Bearer token | Customer |
| POST | `/api/payments/saved/` | payments_saved_create | Bearer token | Customer |
| GET | `/api/payments/saved/{id}/` | payments_saved_retrieve | Bearer token | Customer |
| PUT | `/api/payments/saved/{id}/` | payments_saved_update | Bearer token | Customer |
| PATCH | `/api/payments/saved/{id}/` | payments_saved_partial_update | Bearer token | Customer |
| DELETE | `/api/payments/saved/{id}/` | payments_saved_destroy | Bearer token | Customer |
| POST | `/api/payments/start/` | Start paying for an order | Bearer token | Any logged-in user |
| GET | `/api/payments/vendor/` | Completed payments for my products and pets (vendors) | Bearer token | Vendor |
| POST | `/api/payments/webhook/` | Payment gateway webhook (called by the gateway, not the frontend) | Optional token | Anyone |

## pets

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/pets/` | List or create pet listings | Bearer token | Vendor |
| POST | `/api/pets/` | List or create pet listings | Bearer token | Vendor |
| GET | `/api/pets/admin/` | List every pet listing (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/pets/admin/` | List every pet listing (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/pets/admin/businesses/` | pets_admin_businesses_list | Bearer token | Admin, System Admin |
| GET | `/api/pets/admin/pending/` | List listings waiting for review (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/pets/admin/{id}/` | View any pet listing (administrators) | Bearer token | Admin, System Admin |
| PUT | `/api/pets/admin/{id}/` | Edit any pet listing (administrators) | Bearer token | Admin, System Admin |
| PATCH | `/api/pets/admin/{id}/` | Edit any pet listing (administrators) | Bearer token | Admin, System Admin |
| DELETE | `/api/pets/admin/{id}/` | Remove a pet listing (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/pets/admin/{id}/approve/` | Approve a pet listing (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/pets/admin/{id}/reject/` | Reject a pet listing (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/pets/bulk-upload/` | Bulk upload pet listings (vendors) | Bearer token | Vendor |
| GET | `/api/pets/bulk-upload/template/` | Download the bulk upload CSV template | Optional token | Anyone |
| GET | `/api/pets/public/` | Browse pet listings | Optional token | Anyone |
| GET | `/api/pets/public/locations/` | Towns that have pet listings | Optional token | Anyone |
| GET | `/api/pets/public/{id}/` | View one pet listing | Optional token | Anyone |
| GET | `/api/pets/trending-searches/` | Most searched pet terms | Optional token | Anyone |
| DELETE | `/api/pets/{id}/` | Deactivate a pet listing | Bearer token | Vendor |
| PUT | `/api/pets/{id}/edit/` | Edit a pet listing | Bearer token | Vendor |
| PATCH | `/api/pets/{id}/edit/` | Edit a pet listing | Bearer token | Vendor |

## products

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/products/` | products_list | Bearer token | Anyone |
| POST | `/api/products/` | products_create | Bearer token | Vendor, Admin, System Admin |
| GET | `/api/products/admin/merchandise/products/` | Product sales and stock (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/products/admin/pending/` | List products waiting for review (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/products/admin/vendors/performance/` | Sales and stock by vendor (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/products/admin/{id}/approve/` | Approve a product (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/products/admin/{id}/reject/` | Reject a product (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/products/bulk-upload/` | Bulk upload merchandise (vendors) | Bearer token | Vendor |
| GET | `/api/products/bulk-upload/template/` | Download the merchandise bulk upload CSV template | Optional token | Anyone |
| GET | `/api/products/public/` | products_public_list | Optional token | Anyone |
| GET | `/api/products/public/{id}/` | products_public_retrieve | Optional token | Anyone |
| GET | `/api/products/{id}/` | products_retrieve | Bearer token | Anyone |
| PUT | `/api/products/{id}/` | products_update | Bearer token | Vendor, Admin, System Admin |
| PATCH | `/api/products/{id}/` | products_partial_update | Bearer token | Vendor, Admin, System Admin |
| DELETE | `/api/products/{id}/` | products_destroy | Bearer token | Vendor, Admin, System Admin |
| POST | `/api/products/{product_pk}/images/` | products_images_create | Bearer token | Vendor, Admin, System Admin |
| DELETE | `/api/products/{product_pk}/images/{id}/` | products_images_destroy | Bearer token | Vendor, Admin, System Admin |

## reports

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/reports/` | Submit a report | Bearer token | Any logged-in user |
| GET | `/api/reports/admin/` | Report queue (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/reports/admin/{id}/` | One report (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/reports/admin/{id}/remove/` | Remove the reported item (administrators) | Bearer token | Admin, System Admin |
| PATCH | `/api/reports/admin/{id}/status/` | Dismiss a report (administrators) | Bearer token | Admin, System Admin |

## reviews

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| POST | `/api/reviews/` | Write a review (customers) | Bearer token | Any logged-in user |
| GET | `/api/reviews/can-review/` | Can I review this? | Bearer token | Any logged-in user |
| GET | `/api/reviews/mine/` | My reviews | Bearer token | Any logged-in user |
| DELETE | `/api/reviews/replies/{id}/` | Delete a reply (author or admin) | Bearer token | Any logged-in user |
| GET | `/api/reviews/vendor/` | Reviews across my businesses (vendors) | Bearer token | Vendor |
| GET | `/api/reviews/{id}/` | Edit or delete my review | Bearer token | Any logged-in user |
| PATCH | `/api/reviews/{id}/` | Edit or delete my review | Bearer token | Any logged-in user |
| DELETE | `/api/reviews/{id}/` | Edit or delete my review | Bearer token | Any logged-in user |
| GET | `/api/reviews/{id}/replies/` | Replies under a review (public) | Optional token | Anyone |
| POST | `/api/reviews/{id}/replies/` | Reply to a review (vendors only) | Bearer token | Vendor |
| PATCH | `/api/reviews/{id}/visibility/` | Hide or restore a review (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/reviews/{kind}/{id}/` | Reviews of one item (public) | Optional token | Anyone |
| GET | `/api/vendor/reviews/` | Reviews across my businesses (vendors) | Bearer token | Vendor |

## services

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/services/` | List my services | Bearer token | Vendor |
| POST | `/api/services/` | Add a service | Bearer token | Vendor |
| GET | `/api/services/admin/` | List services by review status (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/services/admin/create/` | Create a service for a business (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/services/admin/pending/` | List services waiting for review (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/services/admin/{id}/approve/` | Approve a service (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/services/admin/{id}/reject/` | Reject a service (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/services/bulk-upload/` | Bulk upload services (vendors) | Bearer token | Vendor |
| GET | `/api/services/bulk-upload/template/` | Download the services bulk upload CSV template | Optional token | Anyone |
| GET | `/api/services/public/` | Browse available pet services | Optional token | Anyone |
| GET | `/api/services/public/{id}/` | View public service details | Optional token | Anyone |
| GET | `/api/services/{id}/` | View one of my services | Bearer token | Vendor |
| PUT | `/api/services/{id}/` | Edit a service | Bearer token | Vendor |
| PATCH | `/api/services/{id}/` | Edit a service | Bearer token | Vendor |
| DELETE | `/api/services/{id}/` | Remove a service | Bearer token | Vendor |
| GET | `/api/services/{service_id}/availability/` | Weekly availability calendar for a service | Bearer token | Vendor |
| GET | `/api/services/{service_id}/slots/` | List a service's time slots | Bearer token | Vendor |
| POST | `/api/services/{service_id}/slots/` | Add a time slot | Bearer token | Vendor |
| DELETE | `/api/services/{service_id}/slots/{id}/` | Remove a time slot | Bearer token | Vendor |
| GET | `/api/services/{service_id}/weekly-hours/` | Weekly opening hours of a service | Optional token | Anyone |

## support

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/support/requests/` | List or create my support requests | Bearer token | Customer, Vendor |
| POST | `/api/support/requests/` | List or create my support requests | Bearer token | Customer, Vendor |
| GET | `/api/support/requests/{request_id}/` | Retrieve my support request | Bearer token | Customer, Vendor |
| GET | `/api/support/requests/{request_id}/messages/` | List or reply to my support request messages | Bearer token | Customer, Vendor |
| POST | `/api/support/requests/{request_id}/messages/` | List or reply to my support request messages | Bearer token | Customer, Vendor |

## vendor-dashboard

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/vendor/dashboard/stats/` | Vendor dashboard statistics | Bearer token | Vendor |

## vendor-transactions

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/vendor/transactions/bookings/` | List my service bookings | Bearer token | Vendor |
| GET | `/api/vendor/transactions/orders/` | List my merchandise orders | Bearer token | Vendor |
| GET | `/api/vendor/transactions/pet-sales/` | List my pet sales | Bearer token | Vendor |

## wallet

| Method | Path | What it does | Auth | Who can call it |
|---|---|---|---|---|
| GET | `/api/admin/wallet/withdrawals/` | All withdrawal requests (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/admin/wallet/withdrawals/summary/` | Withdrawal totals by status (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/admin/wallet/withdrawals/{id}/` | One withdrawal with the full account number (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/admin/wallet/withdrawals/{id}/approve/` | Approve a withdrawal (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/admin/wallet/withdrawals/{id}/mark-paid/` | Mark an approved withdrawal as paid (administrators) | Bearer token | Admin, System Admin |
| POST | `/api/admin/wallet/withdrawals/{id}/reject/` | Reject a withdrawal and return the money (administrators) | Bearer token | Admin, System Admin |
| GET | `/api/vendor/wallet/` | My wallet balances (vendors) | Bearer token | Vendor |
| GET | `/api/vendor/wallet/payout-methods/` | My payout methods (vendors) | Bearer token | Vendor |
| POST | `/api/vendor/wallet/payout-methods/` | My payout methods (vendors) | Bearer token | Vendor |
| GET | `/api/vendor/wallet/payout-methods/{id}/` | One of my payout methods (vendors) | Bearer token | Vendor |
| PUT | `/api/vendor/wallet/payout-methods/{id}/` | One of my payout methods (vendors) | Bearer token | Vendor |
| PATCH | `/api/vendor/wallet/payout-methods/{id}/` | One of my payout methods (vendors) | Bearer token | Vendor |
| DELETE | `/api/vendor/wallet/payout-methods/{id}/` | One of my payout methods (vendors) | Bearer token | Vendor |
| GET | `/api/vendor/wallet/transactions/` | My wallet history (vendors) | Bearer token | Vendor |
| GET | `/api/vendor/wallet/withdrawals/` | My withdrawals (vendors) | Bearer token | Vendor |
| POST | `/api/vendor/wallet/withdrawals/` | Request a withdrawal (vendors) | Bearer token | Vendor |
| GET | `/api/vendor/wallet/withdrawals/{id}/` | One of my withdrawals (vendors) | Bearer token | Vendor |
