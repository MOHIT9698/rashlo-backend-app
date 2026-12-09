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

A store account's shop: one per store account. Customers find shops by location.

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | |
| `owner_id` | integer, FK `users.id` **ON DELETE CASCADE** | no | – | The store account. **Unique** (`uq_shops_owner_id`) |
| `name` | varchar(100) | no | – | Shop name |
| `phone_number` | varchar(16) | no | – | E.164; the owner's number unless they set another |
| `full_address` | varchar(500) | no | – | |
| `latitude`, `longitude` | double | no | – | Location, used by search |
| `is_active` | boolean | no | `true` | `false` hides it from search and from being chosen as a trusted shop |
| `created_at`, `updated_at` | timestamptz | no | now | |

Index `ix_shops_latitude_longitude` serves the search's bounding-box filter. Search narrows by that box in
SQL, then computes the exact (haversine) distance in Python. That is fine for thousands of shops in a
radius; move to PostGIS (`ST_DWithin` on a `geography` column) if it ever needs more.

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

Only what the customer profile needs today (`my_orders_count`, `last_order`). Items, totals, status flow
and delivery address come with the ordering APIs.

| Column | Type | Null | Default | Description |
|---|---|---|---|---|
| `id` | integer, PK | no | serial | |
| `customer_id` | integer, FK `users.id` **ON DELETE SET NULL** | yes | – | Null once the customer deleted their account; the shop keeps the order |
| `shop_id` | integer, FK `shops.id` **ON DELETE SET NULL**, indexed | yes | – | |
| `status` | varchar(20) | no | `placed` | |
| `created_at` | timestamptz | no | now | The order date |

Index `ix_orders_customer_created (customer_id, created_at)` serves the count and the last order.

## Migrations

| File | Revision | What it does |
|---|---|---|
| `20261130_0001_create_users_and_otp_requests.py` | `0001` | Creates `users` and `otp_requests` with their constraints and index |
| `20261202_0002_customer_profile_shops_orders.py` | `0002` | Creates `shops`, `customer_addresses`, `customer_trusted_shops`, `orders`; widens `otp_requests.purpose` to varchar(20) and allows `delete_account` |

```bash
env/bin/alembic upgrade head                         # apply everything
env/bin/alembic downgrade -1                         # undo the last one
env/bin/alembic revision --autogenerate -m "add x"   # after changing a model; review the file
env/bin/alembic check                                # fails if models and migrations differ
```

Rules: a model change ships with its migration in the same commit, and there is always exactly one head
(`scripts/pre_pr_checks.sh` checks this). The DB URL comes from `.env` (`alembic/env.py`), never from
`alembic.ini`.
