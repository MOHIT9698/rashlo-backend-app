# Configuration

All settings are read from environment variables, or from `.env` in the project root when running
locally. They are defined (with types and defaults) in `config.py`; `.env.example` lists every key.
**`.env` is never committed** (it is in `.gitignore`).

The app checks the settings at startup and **refuses to start** if:
- the DB settings are incomplete (and `DATABASE_URL` is not set),
- `SECRET_KEY` is shorter than 32 characters,
- `SMS_PROVIDER=mock` while `ENV` is not `local`,
- `SMS_PROVIDER=sns` without `AWS_REGION`,
- `SMS_PROVIDER=mock` and `OTP_MOCK_CODE` is not `OTP_LENGTH` digits.

## App

| Key | Default | Required | Description |
|---|---|---|---|
| `APP_NAME` | `Rashloo` | no | Shown in the API docs title and in the SMS text ("123456 is your Rashloo verification code…") |
| `ENV` | `local` | no | `local`, `dev`, `staging` or `prod`. `prod` switches off `/api/v1/docs` and the OpenAPI JSON. Only `local` allows the mock SMS. |
| `DEBUG` | `false` | no | `true`: debug-level logs and a daily log file in `utilis/logs/` |

## Database

| Key | Default | Required | Description |
|---|---|---|---|
| `DB_HOST` | – | yes* | Postgres host (`localhost` locally; `db` inside docker compose) |
| `DB_PORT` | – | yes* | Postgres port (`5441` with the bundled docker compose) |
| `DB_USER` | – | yes* | Postgres user |
| `DB_PASSWORD` | – | yes* | Postgres password |
| `DB_DATABASE` | – | yes* | Database name |
| `DATABASE_URL` | – | no | Full SQLAlchemy URL. When set it **replaces** the five `DB_*` keys (*then they're not required). Tests use it for SQLite. |

The built URL is `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE` (psycopg 3 driver).

## CORS

| Key | Default | Description |
|---|---|---|
| `CORS_ORIGINS` | `["http://localhost:3000"]` | JSON list of web origins allowed to call the API. Mobile apps don't need an entry. |

## Tokens

| Key | Default | Required | Description |
|---|---|---|---|
| `SECRET_KEY` | – | **yes** | At least 32 characters. Signs the JWTs **and** keys the OTP hashes. Changing it logs everyone out and invalidates pending OTPs. Use a different one per environment: `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `JWT_ALGORITHM` | `HS256` | no | JWT signing algorithm |
| `ACCESS_TOKEN_MINUTES` | `21600` (15 days) | no | Access token lifetime in minutes. Keep it shorter than `REFRESH_TOKEN_DAYS`. |
| `REFRESH_TOKEN_DAYS` | `30` | no | Refresh token lifetime in days |

## Mobile numbers

| Key | Default | Description |
|---|---|---|
| `DEFAULT_COUNTRY_CODE` | `+91` | Added to a bare 10-digit number. Numbers are stored in E.164 (`+919876543210`). |

## OTP

| Key | Default | Description |
|---|---|---|
| `OTP_LENGTH` | `6` | Digits in a generated OTP |
| `OTP_EXPIRY_SECONDS` | `300` | How long an OTP is valid; also returned to the app as `expires_in` |
| `OTP_MAX_ATTEMPTS` | `5` | Wrong codes allowed per OTP before it is locked |
| `OTP_RESEND_SECONDS` | `30` | Minimum gap between OTPs for one number + purpose; returned as `resend_in` |
| `OTP_MAX_PER_HOUR` | `5` | Most OTPs one number can get in a rolling hour (register, login and delete-account together) |

## Customers and shops

| Key | Default | Description |
|---|---|---|
| `MAX_CUSTOMER_ADDRESSES` | `3` | Most saved addresses per customer. The error message says 3: change it in `Messages.ADDRESS_LIMIT_REACHED` too. |
| `SHOP_SEARCH_DEFAULT_RADIUS_KM` | `5` | Radius `/shops/search` uses when the app sends none |
| `SHOP_SEARCH_MAX_RADIUS_KM` | `25` | Largest `radius_km` the app may ask for |
| `MAX_SHOPS_ADDED_PER_CUSTOMER` | `5` | Most local shops one customer can add. The error message says 5: change it in `Messages.SHOP_ADD_LIMIT_REACHED` too. |

## SMS

| Key | Default | Required | Description |
|---|---|---|---|
| `SMS_PROVIDER` | `mock` | no | `mock`: no SMS, the OTP is always `OTP_MOCK_CODE` (only with `ENV=local`). `sns`: real SMS via AWS SNS. |
| `OTP_MOCK_CODE` | `123456` | no | The dummy OTP in mock mode. Must be `OTP_LENGTH` digits. |
| `AWS_REGION` | – | with `sns` | AWS region for SNS, e.g. `ap-south-1` (Mumbai) |
| `AWS_ACCESS_KEY_ID` | – | no | Leave empty on AWS (ECS/EC2/Lambda) to use the IAM role; set it for running elsewhere |
| `AWS_SECRET_ACCESS_KEY` | – | no | Goes with `AWS_ACCESS_KEY_ID` |
| `SNS_SENDER_ID` | – | no | Alphanumeric sender id shown on the SMS (e.g. `RASHLO`), where the country supports it |

The IAM principal needs `sns:Publish`. The SMS is sent as **Transactional**.

> **India (DLT):** Indian carriers only deliver SMS whose sender id and text template are registered on a
> DLT portal. Register the template
> `{#var#} is your Rashloo verification code. It expires in {#var#} minutes. Do not share it with anyone.`
> and set the Entity ID / Template ID in SNS (SNS → Text messaging → Origination). The text is built in
> `business_logic/sms.send_otp`; if you change it, register the new template too.
>
> To switch to another provider (MSG91, Twilio, …), change only `business_logic/sms.py` and add a value
> to `SMS_PROVIDER`. Nothing else calls the SMS provider.

## Example: production `.env`

```env
APP_NAME=Rashloo
ENV=prod
DEBUG=false
DB_HOST=rashloo.xxxxx.ap-south-1.rds.amazonaws.com
DB_PORT=5432
DB_USER=rashloo
DB_PASSWORD=<from secrets manager>
DB_DATABASE=rashloo
CORS_ORIGINS=["https://app.rashloo.com"]
SECRET_KEY=<48+ random characters>
SMS_PROVIDER=sns
AWS_REGION=ap-south-1
SNS_SENDER_ID=RASHLO
```
