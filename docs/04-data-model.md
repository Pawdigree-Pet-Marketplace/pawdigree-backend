# Data Model

Every table in this file is generated from the Django model definitions, so it matches the code. Regenerate it with `python docs/tools/make_data_model_doc.py` (see `README.md`).

How to read the tables:

- **Null**: the database column can hold NULL.
- **Blank**: the field can be left empty when it is validated. Text fields then store an empty string.
- **Notes**: keys, maximum lengths, digits for money fields, defaults, allowed choices, and what happens to this row when the related row is deleted (`PROTECT` blocks the deletion, `CASCADE` deletes this row too, `SET_NULL` clears the link).
- "Set automatically" fields are filled in by the system.

## accounts

Users, roles, login and registration, Google sign-in, administrator accounts and their audit trail.

### AdminAuditLog

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `actor` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `actor_email` | EmailField |  | yes | max 254 |
| `target` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `target_email` | EmailField |  |  | max 254 |
| `action` | CharField |  |  | max 30; choices: SYSTEM_ADMIN_CREATED, ADMIN_CREATED, ADMIN_ACTIVATED, ADMIN_DEACTIVATED |
| `created_at` | DateTimeField |  |  | set automatically |

### EmailVerificationCode

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `user` | OneToOneField -> accounts.User |  |  | unique; on delete CASCADE |
| `code_hash` | CharField |  |  | max 64 |
| `expires_at` | DateTimeField |  |  |  |
| `attempts` | PositiveSmallIntegerField |  |  | default 0 |
| `last_sent_at` | DateTimeField |  |  |  |

### User

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `password` | CharField |  |  | max 128 |
| `last_login` | DateTimeField | yes | yes |  |
| `is_superuser` | BooleanField |  |  | default False; Designates that this user has all permissions without explicitly assigning them. |
| `username` | CharField |  |  | unique; max 150; Required. 150 characters or fewer. Letters, digits and @/./+/-/_ only. |
| `first_name` | CharField |  | yes | max 150 |
| `last_name` | CharField |  | yes | max 150 |
| `is_staff` | BooleanField |  |  | default False; Designates whether the user can log into this admin site. |
| `is_active` | BooleanField |  |  | default True; Designates whether this user should be treated as active. Unselect this instead of deleting accounts. |
| `date_joined` | DateTimeField |  |  | default now |
| `role` | CharField |  |  | max 20; default 'CUSTOMER'; choices: CUSTOMER, VENDOR, ADMIN, SYSTEM_ADMIN |
| `status` | CharField |  |  | max 20; default 'active'; choices: active, deactivated, suspended |
| `approved` | BooleanField |  |  | default False |
| `phone` | CharField |  | yes | max 20 |
| `delivery_address` | CharField |  | yes | max 255; default '' |
| `delivery_city_district` | CharField |  | yes | max 100; default '' |
| `delivery_instructions` | TextField |  | yes | default '' |
| `email` | EmailField |  |  | max 254 |
| `is_email_verified` | BooleanField |  |  | default False |
| `groups` | ManyToManyField -> auth.Group |  | yes | The groups this user belongs to. A user will get all permissions granted to each of their groups. |
| `user_permissions` | ManyToManyField -> auth.Permission |  | yes | Specific permissions for this user. |

- Unique `unique_email_per_role` on Upper(F(email)), F(role)

## admin_reports

Platform-wide reports for administrators.

### SavedReport

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `name` | CharField |  |  | max 150 |
| `report_type` | CharField |  |  | max 20; choices: overview, users, pets, product-sales, pet-sales |
| `filters` | JSONField |  | yes | default dict |
| `data` | JSONField |  |  |  |
| `generated_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `deleted_at` | DateTimeField | yes | yes |  |
| `deleted_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |

## adoptions

Pet adoption applications and their review.

### AdoptionApplication

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `application_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `pet` | ForeignKey -> pets.Pet |  |  | on delete CASCADE |
| `customer` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `status` | CharField |  |  | max 20; default 'PENDING'; choices: PENDING, INFO_REQUESTED, APPROVED, REJECTED, CANCELLED |
| `home_type` | CharField |  |  | max 20; choices: APARTMENT, HOUSE, OTHER |
| `has_outdoor_space` | BooleanField |  |  | default False |
| `has_other_pets` | BooleanField |  |  | default False |
| `other_pets_details` | CharField |  | yes | max 200 |
| `previous_pet_experience` | CharField |  |  | max 20; choices: NONE, SOME, EXPERIENCED |
| `message` | TextField |  |  | max 2000 |
| `decided_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `decided_at` | DateTimeField | yes | yes |  |
| `decision_reason` | TextField |  | yes |  |

- Unique `one_open_application_per_customer_pet` on customer, pet when status in ('PENDING', 'INFO_REQUESTED')

### AdoptionInfoMessage

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `application` | ForeignKey -> adoptions.AdoptionApplication |  |  | on delete CASCADE |
| `author` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `kind` | CharField |  |  | max 10; choices: REQUEST, REPLY |
| `body` | TextField |  |  | max 2000 |

## audit

Audit log of administrator actions.

### AuditLog

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `actor` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `actor_email` | EmailField |  | yes | max 254 |
| `actor_role` | CharField |  | yes | max 20 |
| `action` | CharField |  |  | max 60 |
| `target_type` | CharField |  | yes | max 60 |
| `target_id` | CharField |  | yes | max 64 |
| `target_label` | CharField |  | yes | max 255 |
| `details` | JSONField |  | yes | default dict |
| `created_at` | DateTimeField |  |  | set automatically |

## bookings

Service bookings, availability and administrator booking actions.

### Booking

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `booking_id` | BigAutoField |  |  | primary key; set automatically |
| `customer` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `service` | ForeignKey -> services.Service |  |  | on delete PROTECT |
| `start_at` | DateTimeField |  |  |  |
| `end_at` | DateTimeField |  |  |  |
| `status` | CharField |  |  | max 20; default 'pending'; choices: pending, accepted, declined, completed, cancelled |
| `payment_method` | CharField |  |  | max 20; default 'at_visit'; choices: online, at_visit |
| `payment_status` | CharField |  |  | max 20; default 'unpaid'; choices: unpaid, paid, refunded |
| `payment_due_at` | DateTimeField | yes | yes |  |
| `accepted_at` | DateTimeField | yes | yes |  |
| `notes` | TextField |  | yes |  |
| `decision_reason` | TextField |  | yes |  |
| `group_id` | UUIDField | yes |  | max 32 |
| `price` | DecimalField | yes |  | 10 digits, 2 decimals |
| `pet_type` | CharField |  | yes | max 20; choices: dog, cat, rabbit, bird, fish, other |
| `pet_name` | CharField |  | yes | max 60 |
| `pet_breed` | CharField |  | yes | max 80 |
| `pet_age_months` | PositiveIntegerField | yes | yes |  |
| `symptoms` | TextField |  | yes |  |

- Check `booking_end_after_start`: end_at > F(start_at)
- Unique `unique_active_booking_per_service_start` on service, start_at when status in ('pending', 'accepted')

## businesses

Vendor businesses and their approval.

### Business

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `vendor` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `name` | CharField |  |  | max 150 |
| `slug` | SlugField |  |  | unique; max 160 |
| `description` | TextField |  |  |  |
| `contact` | CharField |  |  | max 30 |
| `email` | EmailField |  |  | max 254 |
| `address` | CharField |  |  | max 255 |
| `city_district` | CharField |  |  | max 100 |
| `business_type` | CharField | yes | yes | max 20; choices: PET_SALE_ADOPTION, PRODUCT_SELLER, SERVICE_PROVIDER |
| `business_hours` | JSONField |  | yes | default dict |
| `verification_status` | CharField |  |  | max 20; default 'draft'; choices: draft, pending, changes_requested, approved, suspended, rejected |
| `decision_reason` | TextField |  | yes |  |
| `vendor_response` | TextField |  | yes |  |
| `reviewed_at` | DateTimeField | yes | yes |  |
| `is_active` | BooleanField |  |  | default True |
| `logo` | ImageField | yes | yes | max 100 |
| `cover_image` | ImageField | yes | yes | max 100 |
| `categories` | ManyToManyField -> categories.Category |  |  |  |

- Unique `unique_vendor_business_name` on vendor, name

### BusinessCategory

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `business` | ForeignKey -> businesses.Business |  |  | on delete CASCADE |
| `category` | ForeignKey -> categories.Category |  |  | on delete PROTECT |
| `approval_status` | CharField |  |  | max 20; default 'pending'; choices: pending, approved, rejected |

- Unique `unique_business_category` on business, category

### BusinessDecision

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `business` | ForeignKey -> businesses.Business |  |  | on delete CASCADE |
| `decided_by` | ForeignKey -> accounts.User | yes |  | on delete SET_NULL |
| `action` | CharField |  |  | max 20; choices: approve, reject, request_changes, suspend, reapprove |
| `from_status` | CharField |  |  | max 20 |
| `to_status` | CharField |  |  | max 20 |
| `reason` | TextField |  | yes |  |

### BusinessImage

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `business` | ForeignKey -> businesses.Business |  |  | on delete CASCADE |
| `image` | ImageField |  |  | max 100 |
| `alt_text` | CharField |  | yes | max 150 |
| `display_order` | PositiveIntegerField |  |  | default 0 |

## cart

Shopping cart (including the guest cart).

### Cart

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `customer` | OneToOneField -> accounts.User | yes | yes | unique; on delete CASCADE |
| `guest_token` | UUIDField | yes |  | unique; max 32 |

- Check `cart_has_exactly_one_owner`: (customer__isnull = False AND guest_token__isnull = True) OR (customer__isnull = True AND guest_token__isnull = False)

### CartItem

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `cart` | ForeignKey -> cart.Cart |  |  | on delete CASCADE |
| `product` | ForeignKey -> products.Product | yes | yes | on delete CASCADE |
| `pet` | ForeignKey -> pets.Pet | yes | yes | on delete CASCADE |
| `quantity` | PositiveIntegerField |  |  | default 1 |

- Unique `unique_product_per_cart` on cart, product
- Unique `unique_pet_per_cart` on cart, pet
- Check `cart_item_product_xor_pet`: (pet__isnull = True AND product__isnull = False) OR (pet__isnull = False AND product__isnull = True)
- Check `cart_item_pet_quantity_is_one`: pet__isnull = True OR quantity = 1
- Check `cart_item_quantity_at_least_one`: quantity >= 1

## categories

Marketplace categories.

### Category

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `name` | CharField |  |  | unique; max 100 |
| `slug` | SlugField |  | yes | unique; max 120 |
| `description` | TextField |  | yes |  |
| `kind` | CharField |  |  | max 20; choices: pets, merchandise, services |
| `is_active` | BooleanField |  |  | default True |
| `requires_health_details` | BooleanField |  |  | default False |

- Check `category_kind_is_supported`: kind in ('pets', 'merchandise', 'services')

## documents

Documents uploaded for businesses and their review.

### BusinessDocument

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `document_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `uploaded_by` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `document_type` | CharField |  |  | max 30; default 'REGISTRATION'; choices: REGISTRATION, TAX, OTHER, PROFESSIONAL_CERTIFICATE, SUPPORTING_DOCUMENT |
| `review_status` | CharField |  |  | max 25; default 'PENDING'; choices: PENDING, APPROVED, CHANGES_REQUESTED, SUPERSEDED |
| `correction_reason` | TextField |  | yes |  |
| `version` | PositiveIntegerField |  |  | default 1 |
| `previous_version` | ForeignKey -> documents.BusinessDocument | yes | yes | on delete PROTECT |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete PROTECT |
| `reviewed_at` | DateTimeField | yes | yes |  |
| `file` | FileField |  |  | max 100 |
| `original_filename` | CharField |  | yes | max 255 |

- Unique `unique_business_document_replacement` on previous_version when previous_version__isnull = False

### BusinessDocumentReview

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `document` | ForeignKey -> documents.BusinessDocument |  |  | on delete PROTECT |
| `reviewed_by` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `action` | CharField |  |  | max 20; choices: APPROVE, REQUEST_CHANGES |
| `correction_reason` | TextField |  | yes |  |

## favourites

Customers' saved items.

### Favourite

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `customer` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `pet` | ForeignKey -> pets.Pet | yes | yes | on delete CASCADE |
| `product` | ForeignKey -> products.Product | yes | yes | on delete CASCADE |

- Unique `one_favourite_per_customer_pet` on customer, pet
- Unique `one_favourite_per_customer_product` on customer, product
- Check `favourite_is_pet_or_product`: (pet__isnull = False AND product__isnull = True) OR (pet__isnull = True AND product__isnull = False)

## messaging

Conversations and messages between customers and vendors.

### Conversation

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `conversation_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `customer` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `vendor` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `subject` | CharField |  | yes | max 150; default '' |
| `last_message_at` | DateTimeField | yes | yes |  |

- Unique `unique_customer_business_conversation` on customer, business

### Message

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `message_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `conversation` | ForeignKey -> messaging.Conversation |  |  | on delete CASCADE |
| `sender` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `recipient` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `body` | TextField |  |  | max 2000 |
| `is_read` | BooleanField |  |  | default False |
| `read_at` | DateTimeField | yes | yes |  |

## notification

In-app notifications.

### Notification

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `notification_id` | AutoField |  |  | primary key; set automatically |
| `user` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `user_role` | CharField |  |  | max 20 |
| `business` | ForeignKey -> businesses.Business | yes | yes | on delete SET_NULL |
| `type` | CharField |  |  | max 30; choices: LISTING_APPROVED, LISTING_REJECTED, LISTING_PENDING, ORDER_PLACED, PAYMENT_CONFIRMED, PAYMENT_FAILED, NEW_ORDER, NEW_PET_SALE, ORDER_STATUS, ORDER_CANCELLED, ORDER_EXPIRED, REFUND_REQUIRED, REFUND_CONFIRMED, BOOKING_NEW, BOOKING_UPDATED, BOOKING_CANCELLED, BOOKING_RESCHEDULED, BOOKING_REMINDER, ADOPTION_NEW, ADOPTION_REPLY, ADOPTION_UPDATE, BUSINESS_VERIFICATION, NEW_REVIEW, REVIEW_REPLY, CONVERSATION_NEW, CONVERSATION_MESSAGE, SUPPORT_REQUEST_NEW, SUPPORT_MESSAGE, SUPPORT_ASSIGNED, SUPPORT_STATUS, WITHDRAWAL_REQUESTED, WITHDRAWAL_APPROVED, WITHDRAWAL_REJECTED, WITHDRAWAL_PAID, REFUND_REQUEST_NEW, REFUND_REQUEST_APPROVED, REFUND_REQUEST_REJECTED, REFUND_REQUEST_PROCESSED |
| `message` | TextField |  |  |  |
| `reference_type` | CharField |  | yes | max 30 |
| `reference_id` | CharField |  | yes | max 40; Id of the related record (string: some ids are UUIDs). |
| `event_key` | CharField | yes |  | unique; max 120; default None |
| `is_read` | BooleanField |  |  | default False |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |

## orders

Orders, vendor orders and refunds.

### Order

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `customer` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `status` | CharField |  |  | max 20; default 'PENDING_PAYMENT'; choices: PENDING_PAYMENT, PAID, CANCELLED, EXPIRED |
| `items_subtotal` | DecimalField |  |  | 12 digits, 2 decimals; default 0.00 |
| `total_amount` | DecimalField |  |  | 12 digits, 2 decimals; default 0.00 |
| `expires_at` | DateTimeField | yes | yes |  |
| `shipping_name` | CharField |  | yes | max 150; default '' |
| `shipping_phone` | CharField |  | yes | max 20; default '' |
| `shipping_address` | CharField |  | yes | max 255; default '' |
| `shipping_city_district` | CharField |  | yes | max 100; default '' |
| `notes` | TextField |  | yes | default '' |

### OrderItem

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `vendor_order` | ForeignKey -> orders.VendorOrder |  |  | on delete CASCADE |
| `product` | ForeignKey -> products.Product | yes | yes | on delete PROTECT |
| `pet` | ForeignKey -> pets.Pet | yes | yes | on delete PROTECT |
| `quantity` | PositiveIntegerField |  |  |  |
| `unit_price` | DecimalField |  |  | 10 digits, 2 decimals |

- Unique `unique_product_per_vendor_order` on vendor_order, product
- Unique `unique_pet_per_vendor_order` on vendor_order, pet
- Check `order_item_quantity_gte_1`: quantity >= 1
- Check `order_item_product_xor_pet`: (pet__isnull = True AND product__isnull = False) OR (pet__isnull = False AND product__isnull = True)
- Check `order_item_pet_quantity_is_one`: pet__isnull = True OR quantity = 1

### RefundRequest

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `vendor_order` | ForeignKey -> orders.VendorOrder |  |  | on delete PROTECT |
| `customer` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `reason` | CharField |  |  | max 12; choices: DAMAGED, WRONG_ITEM, DEFECTIVE, OTHER |
| `description` | TextField |  |  |  |
| `amount` | DecimalField |  |  | 12 digits, 2 decimals |
| `status` | CharField |  |  | max 10; default 'REQUESTED'; choices: REQUESTED, APPROVED, REJECTED, PROCESSED |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `reviewed_at` | DateTimeField | yes | yes |  |
| `rejection_reason` | TextField |  | yes | default '' |
| `processed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `processed_at` | DateTimeField | yes | yes |  |
| `gateway_reference` | CharField | yes | yes | unique; max 100 |

- Unique `one_open_refund_request_per_vendor_order` on vendor_order when status in ('REQUESTED', 'APPROVED')

### RefundSettings

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `return_window_days` | PositiveSmallIntegerField |  |  | default 7; Days after delivery that a customer can ask for a refund. 0 turns refund requests off. Placeholder until the policy is set. |
| `allow_pet_refunds` | BooleanField |  |  | default False; Let customers ask for a refund on an order that contains a pet. Placeholder until the policy is set. |

### VendorOrder

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `order` | ForeignKey -> orders.Order |  |  | on delete CASCADE |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `status` | CharField |  |  | max 20; default 'PENDING_PAYMENT'; choices: PENDING_PAYMENT, PAID, PROCESSING, SHIPPED, DELIVERED, CANCELLED, EXPIRED |
| `refund_status` | CharField |  |  | max 10; default 'NONE'; choices: NONE, REQUIRED, REFUNDED |
| `refund_amount` | DecimalField |  |  | 12 digits, 2 decimals; default 0.00 |
| `cancelled_at` | DateTimeField | yes | yes |  |
| `cancelled_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `cancel_reason` | CharField |  | yes | max 500 |

- Unique `unique_order_business` on order, business

### VendorOrderStatusEvent

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `vendor_order` | ForeignKey -> orders.VendorOrder |  |  | on delete CASCADE |
| `from_status` | CharField |  | yes | max 20; default '' |
| `to_status` | CharField |  |  | max 20; choices: PENDING_PAYMENT, PAID, PROCESSING, SHIPPED, DELIVERED, CANCELLED, EXPIRED |
| `changed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |

## payments

Payments, payment gateways (Pesapal and a sandbox) and payment refunds.

### BookingPayment

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `booking` | ForeignKey -> bookings.Booking |  |  | on delete PROTECT |
| `method` | CharField |  |  | max 30 |
| `amount` | DecimalField |  |  | 12 digits, 2 decimals |
| `currency` | CharField |  |  | max 3 |
| `status` | CharField |  |  | max 20; default 'PENDING'; choices: PENDING, PAID, FAILED, REFUND_REQUIRED |
| `gateway_reference` | CharField |  |  | unique; max 100 |
| `gateway_transaction_id` | CharField |  | yes | max 100 |
| `payment_url` | URLField |  | yes | max 500 |
| `failure_reason` | CharField |  | yes | max 255 |
| `gateway_payload` | JSONField |  | yes | default dict |
| `paid_at` | DateTimeField | yes | yes |  |

- Unique `one_open_payment_per_booking` on booking when status in ('PENDING', 'PAID')

### Payment

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `order` | OneToOneField -> orders.Order |  |  | unique; on delete PROTECT |
| `method` | CharField |  |  | max 30 |
| `amount` | DecimalField |  |  | 12 digits, 2 decimals |
| `currency` | CharField |  |  | max 3 |
| `status` | CharField |  |  | max 20; default 'PENDING'; choices: PENDING, PAID, FAILED, REFUND_REQUIRED, REFUNDED |
| `gateway_reference` | CharField |  |  | unique; max 100 |
| `gateway_transaction_id` | CharField |  | yes | max 100 |
| `payment_url` | URLField |  | yes | max 500 |
| `failure_reason` | CharField |  | yes | max 255 |
| `gateway_payload` | JSONField |  | yes | default dict |
| `paid_at` | DateTimeField | yes | yes |  |

### PaymentRefund

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `payment` | OneToOneField -> payments.Payment |  |  | unique; on delete PROTECT |
| `refunded_by` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `amount` | DecimalField |  |  | 12 digits, 2 decimals |
| `currency` | CharField |  |  | max 3 |
| `reason` | CharField |  | yes | max 500 |
| `gateway_reference` | CharField |  |  | unique; max 100 |

### SavedPaymentPreference

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `customer` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `provider` | CharField |  |  | max 30; choices: airtel_money, mtn_momo |
| `phone_number` | CharField |  |  | max 20; Normalized Ugandan mobile number (07XXXXXXXX). |

- Unique `one_saved_payment_preference_per_customer` on customer

## pets

Pet listings.

### Pet

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `pet_id` | AutoField |  |  | primary key; set automatically |
| `vendor` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `business` | ForeignKey -> businesses.Business |  |  | on delete CASCADE |
| `listing_type` | CharField |  |  | max 10; default 'ADOPTION'; choices: ADOPTION, SALE |
| `name` | CharField |  |  | max 100 |
| `species` | CharField |  |  | max 100; default 'unknown' |
| `breed` | CharField |  | yes | max 100 |
| `age` | PositiveIntegerField |  |  | Age in months |
| `gender` | CharField |  |  | max 10; choices: MALE, FEMALE, UNKNOWN |
| `size` | CharField |  |  | max 10; choices: SMALL, MEDIUM, LARGE |
| `description` | TextField |  | yes |  |
| `approved` | BooleanField |  |  | default False |
| `rejection_reason` | TextField |  | yes |  |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `reviewed_at` | DateTimeField | yes | yes |  |
| `is_active` | BooleanField |  |  | default True |
| `price` | DecimalField | yes | yes | 10 digits, 2 decimals; Price is required for pets listed for sale. |
| `adoption_status` | CharField |  |  | max 10; default 'AVAILABLE'; choices: AVAILABLE, PENDING, ADOPTED, RESERVED, SOLD |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |

### PetImage

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `image_id` | AutoField |  |  | primary key; set automatically |
| `pet` | ForeignKey -> pets.Pet |  |  | on delete CASCADE |
| `image` | ImageField |  |  | max 100 |
| `is_primary` | BooleanField |  |  | default False |
| `position` | PositiveSmallIntegerField |  |  | default 0 |
| `created_at` | DateTimeField |  |  | set automatically |

### PetSearchTerm

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `term` | CharField |  |  | unique; max 60 |
| `count` | PositiveIntegerField |  |  | default 1 |
| `last_searched_at` | DateTimeField |  |  | default now |

## products

Product listings.

### Product

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `category` | ForeignKey -> categories.Category |  |  | on delete PROTECT |
| `name` | CharField |  |  | max 150 |
| `description` | TextField |  | yes |  |
| `price` | DecimalField |  |  | 10 digits, 2 decimals |
| `stock_quantity` | PositiveIntegerField |  |  | default 0 |
| `is_active` | BooleanField |  |  | default True |
| `approved` | BooleanField |  |  | default False |
| `rejection_reason` | TextField |  | yes |  |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `reviewed_at` | DateTimeField | yes | yes |  |

### ProductImage

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `product` | ForeignKey -> products.Product |  |  | on delete CASCADE |
| `image` | ImageField |  |  | max 100 |
| `alt_text` | CharField |  | yes | max 150 |
| `display_order` | PositiveIntegerField |  |  | default 0 |

## reports

Reports submitted by users.

### Report

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `reporter` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `reason` | CharField |  |  | max 22; choices: INAPPROPRIATE_CONTENT, MISLEADING_INFORMATION, SUSPECTED_FRAUD, OFFENSIVE_CONTENT, SUSPICIOUS_ACTIVITY, OTHER |
| `description` | TextField |  |  |  |
| `reported_item_type` | CharField |  |  | max 10; choices: PET, PRODUCT, SERVICE, GENERAL, REVIEW |
| `reported_item_id` | CharField | yes | yes | max 64 |
| `status` | CharField |  |  | max 20; default 'PENDING'; choices: PENDING, DISMISSED, RESOLVED |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `reviewed_at` | DateTimeField | yes | yes |  |
| `resolution_note` | TextField |  | yes |  |

- Check `report_general_item_id_null`: (NOT (reported_item_type = 'GENERAL')) OR reported_item_id__isnull = True

## reviews

Reviews and vendor replies.

### Review

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `customer` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `product` | ForeignKey -> products.Product | yes | yes | on delete CASCADE |
| `service` | ForeignKey -> services.Service | yes | yes | on delete CASCADE |
| `pet` | ForeignKey -> pets.Pet | yes | yes | on delete CASCADE |
| `rating` | PositiveSmallIntegerField |  |  |  |
| `comment` | TextField |  | yes | max 1000; default '' |
| `is_visible` | BooleanField |  |  | default True |

- Check `review_rating_between_1_and_5`: rating >= 1 AND rating <= 5
- Check `review_exactly_one_target`: (pet__isnull = True AND product__isnull = False AND service__isnull = True) OR (pet__isnull = True AND product__isnull = True AND service__isnull = False) OR (pet__isnull = False AND product__isnull = True AND service__isnull = True)
- Unique `one_review_per_customer_product` on customer, product when product__isnull = False
- Unique `one_review_per_customer_service` on customer, service when service__isnull = False
- Unique `one_review_per_customer_pet` on customer, pet when pet__isnull = False

### ReviewReply

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `review` | ForeignKey -> reviews.Review |  |  | on delete CASCADE |
| `author` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `body` | TextField |  |  | max 1000 |

## services

Vendor services.

### AvailabilitySlot

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `slot_id` | BigAutoField |  |  | primary key; set automatically |
| `service` | ForeignKey -> services.Service |  |  | on delete CASCADE |
| `weekday` | PositiveSmallIntegerField |  |  | choices: 0, 1, 2, 3, 4, 5, 6 |
| `start_time` | TimeField |  |  |  |
| `end_time` | TimeField |  |  |  |

- Check `slot_end_after_start`: end_time > F(start_time)
- Unique `unique_slot_start_per_service_day` on service, weekday, start_time

### Service

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `service_id` | BigAutoField |  |  | primary key; set automatically |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `category` | ForeignKey -> categories.Category | yes | yes | on delete PROTECT |
| `name` | CharField |  |  | max 150 |
| `service_type` | CharField |  |  | max 100 |
| `description` | TextField |  |  |  |
| `image` | ImageField | yes | yes | max 100 |
| `price` | DecimalField |  |  | 10 digits, 2 decimals |
| `duration` | PositiveIntegerField |  |  |  |
| `allow_online_payment` | BooleanField |  |  | default False |
| `availability_status` | CharField |  |  | max 20; default 'available'; choices: available, unavailable |
| `is_active` | BooleanField |  |  | default True |
| `approved` | BooleanField |  |  | default False |
| `rejection_reason` | TextField |  | yes |  |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `reviewed_at` | DateTimeField | yes | yes |  |

## support

Support requests, messages and attachments.

### SupportAttachment

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `attachment_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `support_request` | ForeignKey -> support.SupportRequest |  |  | on delete PROTECT |
| `message` | ForeignKey -> support.SupportMessage | yes | yes | on delete PROTECT |
| `file` | FileField |  |  | max 100 |
| `uploaded_by` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `uploaded_at` | DateTimeField |  |  | set automatically |

### SupportMessage

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `message_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `support_request` | ForeignKey -> support.SupportRequest |  |  | on delete PROTECT |
| `sender` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `body` | TextField |  |  | max 2000 |
| `created_at` | DateTimeField |  |  | set automatically |

### SupportRequest

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `request_id` | UUIDField |  |  | primary key; max 32; default uuid4 |
| `ticket_reference` | CharField |  |  | unique; max 10 |
| `requester` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `requester_type` | CharField |  |  | max 10; choices: CUSTOMER, VENDOR |
| `category` | CharField |  |  | max 32; choices: ACCOUNT_PROFILE, PET_ADOPTION, PET_SALES, MERCHANDISE_ORDERS, PAYMENTS_REFUNDS, SERVICE_BOOKINGS, GENERAL_ENQUIRIES, TECHNICAL_ISSUES, ACCOUNT_VERIFICATION, PET_LISTINGS, PAYMENTS_EARNINGS, SERVICES_AVAILABILITY, OTHER |
| `subject` | CharField |  |  | max 150 |
| `description` | TextField |  |  | max 3000 |
| `status` | CharField |  |  | max 20; default 'OPEN'; choices: OPEN, IN_PROGRESS, RESOLVED, CLOSED |
| `assigned_to` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `resolved_at` | DateTimeField | yes | yes |  |
| `closed_at` | DateTimeField | yes | yes |  |

- Check `support_category_matches_requester`: (category in ('ACCOUNT_PROFILE', 'PET_ADOPTION', 'PET_SALES', 'MERCHANDISE_ORDERS', 'PAYMENTS_REFUNDS', 'SERVICE_BOOKINGS', 'GENERAL_ENQUIRIES', 'TECHNICAL_ISSUES', 'OTHER') AND requester_type = 'CUSTOMER') OR (category in ('ACCOUNT_VERIFICATION', 'PET_LISTINGS', 'MERCHANDISE_ORDERS', 'PAYMENTS_EARNINGS', 'SERVICES_AVAILABILITY', 'GENERAL_ENQUIRIES', 'TECHNICAL_ISSUES', 'OTHER') AND requester_type = 'VENDOR')
- Check `support_request_valid_status`: status in ('OPEN', 'IN_PROGRESS', 'RESOLVED', 'CLOSED')
- Check `support_request_lifecycle_timestamps`: (closed_at__isnull = True AND resolved_at__isnull = True AND status in ('OPEN', 'IN_PROGRESS')) OR (closed_at__isnull = True AND resolved_at__isnull = False AND status = 'RESOLVED') OR (closed_at__isnull = False AND resolved_at__isnull = False AND status = 'CLOSED')

## wallets

Vendor wallet ledger, withdrawals and payout methods.

### PayoutMethod

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `vendor` | ForeignKey -> accounts.User |  |  | on delete CASCADE |
| `kind` | CharField |  |  | max 15; choices: MOBILE_MONEY, BANK |
| `provider` | CharField |  |  | max 100 |
| `account_name` | CharField |  |  | max 120 |
| `account_number_encrypted` | TextField |  |  |  |
| `last_digits` | CharField |  |  | max 4 |
| `is_default` | BooleanField |  |  | default False |

- Unique `one_default_payout_method_per_vendor` on vendor when is_default = True

### WalletEntry

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `vendor` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `vendor_order` | ForeignKey -> orders.VendorOrder | yes | yes | on delete PROTECT |
| `withdrawal` | ForeignKey -> wallets.Withdrawal | yes | yes | on delete PROTECT |
| `refund_request` | ForeignKey -> orders.RefundRequest | yes | yes | on delete PROTECT |
| `entry_type` | CharField |  |  | max 20; choices: EARNING, REFUND_DEDUCTION, WITHDRAWAL, ADJUSTMENT |
| `status` | CharField |  |  | max 10; default 'PENDING'; choices: PENDING, AVAILABLE, VOIDED |
| `gross_amount` | DecimalField |  |  | 12 digits, 2 decimals; default 0.00 |
| `commission_rate` | DecimalField |  |  | 5 digits, 2 decimals; default 0.00 |
| `commission_amount` | DecimalField |  |  | 12 digits, 2 decimals; default 0.00 |
| `net_amount` | DecimalField |  |  | 12 digits, 2 decimals |
| `description` | CharField |  | yes | max 255 |
| `available_at` | DateTimeField | yes | yes |  |
| `release_at` | DateTimeField | yes | yes |  |

- Unique `unique_earning_per_vendor_order` on vendor_order when entry_type = 'EARNING'
- Check `earning_net_is_gross_minus_commission`: (NOT (entry_type = 'EARNING')) OR net_amount = F(gross_amount) - F(commission_amount)
- Unique `one_reservation_per_withdrawal` on withdrawal when entry_type = 'WITHDRAWAL' AND net_amount < 0
- Unique `one_deduction_per_refund_request` on refund_request when entry_type = 'REFUND_DEDUCTION'

### WalletSettings

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `commission_percent` | DecimalField |  |  | 5 digits, 2 decimals; default 0.00; Share of each sale Pawdigree keeps. Applies to new earnings only. |
| `hold_days` | PositiveSmallIntegerField |  |  | default 3; Days after delivery before earnings can be withdrawn. 0 releases them straight away. Applies to future deliveries only. |
| `min_withdrawal_amount` | DecimalField |  |  | 12 digits, 2 decimals; default 50000.00; Smallest amount a vendor can withdraw in one request. |

### Withdrawal

| Field | Type | Null | Blank | Notes |
|---|---|---|---|---|
| `id` | BigAutoField |  |  | primary key; set automatically |
| `created_at` | DateTimeField |  |  | set automatically |
| `updated_at` | DateTimeField |  |  | set automatically |
| `vendor` | ForeignKey -> accounts.User |  |  | on delete PROTECT |
| `business` | ForeignKey -> businesses.Business |  |  | on delete PROTECT |
| `amount` | DecimalField |  |  | 12 digits, 2 decimals |
| `currency` | CharField |  |  | max 10 |
| `status` | CharField |  |  | max 10; default 'REQUESTED'; choices: REQUESTED, APPROVED, REJECTED, PAID |
| `payout_method` | ForeignKey -> wallets.PayoutMethod | yes | yes | on delete SET_NULL |
| `payout_kind` | CharField |  |  | max 15; choices: MOBILE_MONEY, BANK |
| `payout_provider` | CharField |  |  | max 100 |
| `payout_account_name` | CharField |  |  | max 120 |
| `payout_account_encrypted` | TextField |  |  |  |
| `payout_last_digits` | CharField |  |  | max 4 |
| `reviewed_by` | ForeignKey -> accounts.User | yes | yes | on delete SET_NULL |
| `reviewed_at` | DateTimeField | yes | yes |  |
| `rejection_reason` | TextField |  | yes |  |
| `transfer_reference` | CharField |  | yes | max 100 |
| `paid_at` | DateTimeField | yes | yes |  |

- Unique `one_open_withdrawal_per_business` on business when status in ('REQUESTED', 'APPROVED')
