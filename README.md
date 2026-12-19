# Rashloo Backend

The API behind the Rashloo app. People sign up and log in with their **mobile number and a one-time
password (OTP)**. There are two kinds of user: **`customer`** and **`store`**.

Stack: **FastAPI**, **SQLAlchemy 2**, **Alembic**, **PostgreSQL 16**, **PyJWT** for tokens, and **AWS SNS**
for SMS. A mock mode skips the SMS and uses a fixed OTP for local development.

| Doc | What's in it |
|---|---|
| [docs/API.md](docs/API.md) | Every endpoint: request fields, response fields, every success and error message, curl examples |
| [docs/FLOWS.md](docs/FLOWS.md) | The register and login flows step by step, plus the OTP rules (expiry, attempts, resend, limits) |
| [docs/CONFIGURATION.md](docs/CONFIGURATION.md) | Every `.env` key: what it does, its default, and when to change it |
| [docs/DATABASE.md](docs/DATABASE.md) | Every table and column, and how migrations work |
| [docs/FRONTEND_CUSTOMER_PROFILE.md](docs/FRONTEND_CUSTOMER_PROFILE.md) | For the app developers: profile, shops, orders and the store's order handling, with real example responses |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | Folder layout, the route pattern, errors, security decisions, how to add a feature |

---

## Quick start (local)

Requirements: Python 3.12 and Docker (Postgres runs in Docker).

```bash
cd rashloo-backend
python3.12 -m venv env
env/bin/pip install -r requirements-dev.txt

cp .env.example .env              # works as-is locally: mock SMS, OTP is always 123456
docker compose up -d db           # Postgres on localhost:5441
env/bin/alembic upgrade head      # creates the tables

env/bin/uvicorn main:app --reload
```

- Swagger UI: http://localhost:8000/api/v1/docs
- Health check: http://localhost:8000/health

### Dummy OTP for local testing
With `SMS_PROVIDER=mock` (the default in `.env.example`), **no SMS is sent and the OTP is always
`123456`** (`OTP_MOCK_CODE`). The app **refuses to start** with the mock on when `ENV` is anything
other than `local`, so a fixed OTP can never reach a server.

### Try it in 4 calls
```bash
B=http://localhost:8000/api/v1/auth; H='Content-Type: application/json'

# Register: send details, get OTP, verify
curl -X POST $B/register   -H "$H" -d '{"first_name":"Aman","last_name":"Verma","mobile_number":"9876543210","user_type":"customer"}'
curl -X POST $B/verify-otp -H "$H" -d '{"mobile_number":"9876543210","otp":"123456","purpose":"register"}'

# Login: send mobile, get OTP, verify
curl -X POST $B/login      -H "$H" -d '{"mobile_number":"9876543210"}'
curl -X POST $B/verify-otp -H "$H" -d '{"mobile_number":"9876543210","otp":"123456","purpose":"login"}'
```

---

## Endpoints at a glance

All under `/api/v1`.

| Method | Path | Auth | Purpose |
|---|---|---|---|
| POST | `/auth/register` | – | Register step 1: first name, last name, mobile, user type → OTP sent |
| POST | `/auth/login` | – | Login step 1: mobile → OTP sent |
| POST | `/auth/verify-otp` | – | Step 2 of both: mobile + OTP + purpose → user + tokens |
| POST | `/auth/resend-otp` | – | Send a new OTP for a register/login already started |
| POST | `/auth/refresh-token` | – | Swap a refresh token for a new token pair |
| GET | `/auth/me` | Bearer | The logged-in user's profile |
| GET / PATCH | `/customer/profile` | Customer | Profile screen: name, mobile, trusted shop, order count, last order, addresses / edit name |
| GET / POST | `/customer/addresses` | Customer | List / add a saved address (home, work, other; max 3) |
| PATCH / DELETE | `/customer/addresses/{id}` | Customer | Edit (or make default) / delete an address |
| PUT / DELETE | `/customer/trusted-shop` | Customer | Choose or change / remove the shop to order from |
| POST | `/customer/delete-account/send-otp` | Customer | Delete account step 1: OTP to the account's number |
| POST | `/customer/delete-account` | Customer | Delete account step 2: OTP → account deleted permanently |
| GET | `/shops/search` | Bearer | Active shops near a point, nearest first, optional name / verified filter |
| GET | `/shops/nearest` | Bearer | The single closest active shop to a point |
| GET | `/shops/{id}` | Bearer | One active shop |
| POST | `/shops` | Customer | Add a local shop (unverified: can be trusted, takes no orders yet) |
| POST / GET | `/customer/orders` | Customer | Create an order from the cart (delivery with a time slot, or pickup) / order history |
| GET | `/customer/orders/{id}` | Customer | Single order detail |
| POST | `/customer/orders/{id}/cancel` | Customer | Cancel while the shop hasn't accepted |
| GET | `/shops/mine/orders`, `/shops/mine/orders/{id}` | Store | Incoming orders, with the customer |
| POST | `/shops/mine/orders/{id}/accept` | Store | Price every item + delivery fee, accept |
| POST | `/shops/mine/orders/{id}/status` | Store | Out for delivery or ready for pickup / delivered / cancelled |
| GET / PUT | `/shops/mine` | Store | The store account's own shop / create or update it |
| GET | `/health` | – | Liveness check (not versioned) |

Every response uses one envelope:
```json
{"status": true,  "msg": "Logged in successfully.", "data": { ... }}
{"status": false, "msg": "Invalid OTP! Please try again.", "field": "otp"}
```

---

## Commands

```bash
env/bin/uvicorn main:app --reload           # run the API
env/bin/python -m pytest                    # tests (SQLite, mock SMS; no Postgres needed)
env/bin/ruff format . && env/bin/ruff check .
env/bin/alembic upgrade head                # apply migrations
env/bin/alembic revision --autogenerate -m "add x"   # new migration after a model change
env/bin/alembic check                       # models and migrations match?
scripts/pre_pr_checks.sh                    # format + lint + tests + one Alembic head + .env not committed
docker compose --profile full up --build    # Postgres + the API in Docker (port 8000)
```

## Going to a server

1. Set `ENV=dev|staging|prod`, a fresh random `SECRET_KEY`, and the DB settings.
2. Set `SMS_PROVIDER=sns` with `AWS_REGION` and credentials (or an IAM role). See
   [docs/CONFIGURATION.md](docs/CONFIGURATION.md#sms) for the India DLT note.
3. Set `CORS_ORIGINS` to the real frontend URLs.
4. The Docker image runs `alembic upgrade head` and then starts uvicorn on port 8000.

With `ENV=prod`, `/api/v1/docs` and the OpenAPI JSON are switched off.
