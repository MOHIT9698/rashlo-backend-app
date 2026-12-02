# Database

PostgreSQL 16 (SQLite in tests). Tables are defined in `auth/models.py` and created by the Alembic
migrations in `alembic/versions/`.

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
| `purpose` | varchar(10) | no | – | `register` or `login` (check `ck_otp_requests_purpose`) |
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

## Migrations

| File | Revision | What it does |
|---|---|---|
| `20261130_0001_create_users_and_otp_requests.py` | `0001` | Creates `users` and `otp_requests` with their constraints and index |

```bash
env/bin/alembic upgrade head                         # apply everything
env/bin/alembic downgrade -1                         # undo the last one
env/bin/alembic revision --autogenerate -m "add x"   # after changing a model; review the file
env/bin/alembic check                                # fails if models and migrations differ
```

Rules: a model change ships with its migration in the same commit, and there is always exactly one head
(`scripts/pre_pr_checks.sh` checks this). The DB URL comes from `.env` (`alembic/env.py`), never from
`alembic.ini`.
