# Database

PostgreSQL 16 (SQLite in tests, with foreign keys switched on). Tables are defined in each domain's
`models.py` (`auth/`, `shops/`, `customers/`, `orders/`) and created by the Alembic migrations in
`alembic/versions/`.

## `users`

One row per registered person. A row exists only after the mobile number was verified by OTP.

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | User id (the JWT `sub`) |
| `first_name` | varchar(50) | no | – | First name |
| `last_name` | varchar(50) | no | – | Last name |
| `mobile_number` | varchar(16) | no | – | E.164, e.g. `+919876543210`. **Unique** (`uq_users_mobile_number`): one account per phone |
| `user_type` | varchar(20) | no | – | `customer` or `store` (check `ck_users_user_type`) |
| `is_active` | boolean | no | `true` | `false` blocks login, refresh and every protected route |
| `last_login_at` | timestamptz | yes | – | Set on every successful OTP verify |
| `created_at` | timestamptz | no | now | When the account was created |
| `updated_at` | timestamptz | no | now | Updated by the app on every change |

## `otp_requests`

One row per OTP sent. Only the **newest** row for a `(mobile_number, purpose)` can be verified.

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | |
| `mobile_number` | varchar(16) | no | – | E.164 number the OTP was sent to |
| `purpose` | varchar(20) | no | – | `register`, `login` or `delete_account` (check `ck_otp_requests_purpose`) |
| `code_hash` | varchar(64) | no | – | HMAC-SHA256 hex of `mobile:code`, keyed with `SECRET_KEY`. **The OTP itself is never stored.** |
| `payload` | json | yes | – | Register only: `{"first_name", "last_name", "user_type"}`, used to create the user on verify |
| `attempts` | integer | no | 0 | Wrong codes entered so far |
| `expires_at` | timestamptz | no | – | `created_at + OTP_EXPIRY_SECONDS` |
| `verified_at` | timestamptz | yes | – | Set when verified; a verified OTP cannot be used again |
| `created_at` | timestamptz | no | now | Used for the resend cooldown and the hourly cap |

Index `ix_otp_requests_mobile_purpose_created (mobile_number, purpose, created_at)` serves the "newest OTP"
lookup and the hourly count.

**Housekeeping:** rows are kept for the hourly limit and as an audit trail. Delete old ones from time to
time, e.g. a daily `DELETE FROM otp_requests WHERE created_at < now() - interval '7 days';`.

## `shops`

Two kinds: a store account's own shop (`owner_id` set, `verified` true, takes orders) and a local shop a
customer added (`owner_id` null, `verified` false, can be a trusted shop but takes no orders).

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | |
| `owner_id` | integer, FK `users.id` **ON DELETE CASCADE** | yes | – | The store account. **Unique** (`uq_shops_owner_id`). Null for a customer-added shop. |
| `added_by_id` | integer, FK `users.id` **ON DELETE SET NULL**, indexed | yes | – | The customer who added it (max `MAX_SHOPS_ADDED_PER_CUSTOMER` each) |
| `name` | varchar(100) | no | – | Shop name |
| `phone_number` | varchar(16) | yes | – | E.164. A store's shop: the owner's number unless they set another. |
| `full_address` | varchar(500) | no | – | |
| `latitude`, `longitude` | double | no | – | Location, used by search and the delivery-radius check |
| `verified` | boolean | no | `false` | `true` only for a store account's own shop |
| `delivery_radius_km` | double | no | 5 | Orders to addresses farther away are refused |
| `open_now` | boolean | no | `true` | The owner's "open now" switch; `false` refuses new orders |
| `categories_served` | json | no | `[]` | Catalog category ids |
| `is_active` | boolean | no | `true` | `false` hides it from search and from being chosen as a trusted shop |
| `created_at`, `updated_at` | timestamptz | no | now | |

Index `ix_shops_latitude_longitude` serves the search's bounding-box filter. Search narrows by that box in
SQL, then computes the exact (haversine) distance in Python. That is fine for thousands of shops in a
radius; move to PostGIS (`ST_DWithin` on a `geography` column) if it ever needs more. A customer can't add
a shop with the same name (case-insensitive) within 100 m of an existing one.

## `customer_addresses`

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | |
| `customer_id` | integer, FK `users.id` **ON DELETE CASCADE**, indexed | no | – | |
| `address_type` | varchar(10) | no | – | `home`, `work` or `other` (check `ck_customer_addresses_type`) |
| `full_address` | varchar(500) | no | – | |
| `latitude`, `longitude` | double | yes | – | Both set or both null |
| `is_default` | boolean | no | `false` | Exactly one `true` per customer who has any address (kept by the app) |
| `created_at`, `updated_at` | timestamptz | no | now | |

The limit of 3 (`MAX_CUSTOMER_ADDRESSES`) and the single default are enforced in `customers/functions.py`
under a row lock on the customer's `users` row, so parallel requests can't break them.

## `customer_trusted_shops`

At most one row per customer: the shop they order from.

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `customer_id` | integer, PK, FK `users.id` **ON DELETE CASCADE** | no | – | |
| `shop_id` | integer, FK `shops.id` **ON DELETE CASCADE**, indexed | no | – | If the shop is deleted, the customer has no trusted shop again |
| `selected_at` | timestamptz | no | now | When it was chosen or last changed |

## `orders`

The customer sends what they want (no prices); the shop prices every line and sets the delivery fee when it
accepts. The shop name and delivery address are copied in, so an order reads the same after either changes.
The order number shown to people is `ORD-<10000 + id>` (computed, not stored).

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | |
| `customer_id` | integer, FK `users.id` **ON DELETE SET NULL** | yes | – | Null once the customer deleted their account |
| `shop_id` | integer, FK `shops.id` **ON DELETE SET NULL** | yes | – | |
| `shop_name` | varchar(100) | no | – | The shop's name when the order was placed |
| `status` | varchar(20) | no | `placed` | `placed`, `accepted`, `out_for_delivery` (delivery), `ready_for_pickup` (pickup), `delivered`, `cancelled` (check `ck_orders_status`) |
| `payment_method` | varchar(30) | no | `cash_on_delivery` | `cash_on_delivery` or `online` (recorded only, no gateway yet; check `ck_orders_payment_method`) |
| `fulfillment_type` | varchar(10) | no | `delivery` | `delivery` or `pickup` (check `ck_orders_fulfillment_type`) |
| `delivery_slot` | varchar(10) | yes | – | `asap`, `afternoon` or `evening`: required for delivery, null for pickup (check `ck_orders_delivery_slot`). Kept on account deletion. |
| `delivery_address_type` | varchar(10) | yes | – | `home` / `work` / `other`, copied from the address; null for pickup |
| `delivery_address` | varchar(500) | yes | – | Copied from the address. Cleared when the customer deletes their account. |
| `delivery_latitude`, `delivery_longitude` | double | yes | – | Copied; cleared on account deletion |
| `note` | varchar(500) | yes | – | The customer's note for the shop; cleared on account deletion |
| `items_total` | numeric(10,2) | yes | – | Sum of `price × count`; null until accepted |
| `delivery_fee` | numeric(10,2) | yes | – | Set on accept |
| `amount` | numeric(10,2) | yes | – | `items_total + delivery_fee`; null until accepted |
| `created_at` | timestamptz | no | now | The order date |
| `updated_at` | timestamptz | no | now | Last change (status, prices) |

Indexes: `ix_orders_customer_created (customer_id, created_at)` for the customer's history, count and last
order; `ix_orders_shop_created (shop_id, created_at)` for the shop's incoming orders. A customer with an
order in `placed`, `accepted`, `out_for_delivery` or `ready_for_pickup` can't delete their account.

## `order_items`

One cart line per row.

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | The shop prices lines by this id |
| `order_id` | integer, FK `orders.id` **ON DELETE CASCADE**, indexed | no | – | |
| `item_id` | varchar(64) | yes | – | Catalog item id; null for an item the customer typed in |
| `item_name` | varchar(100) | no | – | As it was in the cart |
| `category_id` | varchar(50) | no | – | |
| `brand` | varchar(50) | yes | – | |
| `quantity` | varchar(30) | no | – | Pack size, e.g. `1kg` |
| `count` | integer | no | – | Packs, 1–99 |
| `is_custom` | boolean | no | `false` | |
| `price` | numeric(10,2) | yes | – | Price of one pack, set by the shop on accept |

## Migrations

| File | Revision | What it does |
|---|---|---|
| `20261130_0001_create_users_and_otp_requests.py` | `0001` | Creates `users` and `otp_requests` with their constraints and index |
| `20261202_0002_customer_profile_shops_orders.py` | `0002` | Creates `shops`, `customer_addresses`, `customer_trusted_shops`, `orders`; widens `otp_requests.purpose` to varchar(20) and allows `delete_account` |
| `20261210_0003_orders_items_and_local_shops.py` | `0003` | Customer-added shops (`owner_id`/`phone_number` nullable, `added_by_id`, `verified`) and `delivery_radius_km`, `open_now`, `categories_served`; order details, prices and status checks; creates `order_items`. Existing shops become verified; existing orders get their shop's name. |
| `20261211_0004_order_fulfillment_and_online_payment.py` | `0004` | `orders.fulfillment_type` (delivery / pickup) and `delivery_slot`; `online` payment method; `ready_for_pickup` status. Existing orders become delivery orders with slot `asap`. Downgrade maps `ready_for_pickup` → `accepted` and `online` → `cash_on_delivery`. |

```bash
env/bin/alembic upgrade head                         # apply everything
env/bin/alembic downgrade -1                         # undo the last one
env/bin/alembic revision --autogenerate -m "add x"   # after changing a model; review the file
env/bin/alembic check                                # fails if models and migrations differ
```

Rules: a model change ships with its migration in the same commit, and there is always exactly one head
(`scripts/pre_pr_checks.sh` checks this). The DB URL comes from `.env` (`alembic/env.py`), never from
`alembic.ini`.
