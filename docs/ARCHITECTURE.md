# Architecture and conventions

## Folder layout

```
rashloo-backend/
├── main.py                 app, CORS, routers under /api/v1, exception handlers, /health
├── config.py               Settings (every env key), startup checks, cors_config, db_config
├── database.py             engine, SessionLocal, Base, get_db()
├── models.py               imports every domain's models (for Alembic and tests)
├── routes.py               ROUTERS: every domain router, registered by main.py
├── auth/                   the register / login / OTP domain
│   ├── models.py           User, OtpRequest, UserType, OtpPurpose
│   ├── schema.py           request/response models and field rules
│   ├── functions.py        the logic: start_registration, start_login, resend_otp, verify_otp, refresh_tokens
│   └── routes.py           thin endpoints: validate, one call into functions, customResponse
├── business_logic/         shared code
│   ├── constants.py        Messages: every user-facing message as (msg, status, http_code)
│   ├── exceptions.py       CustomException, ServerException, TokenExpired
│   ├── common.py           customResponse(), @handled (the route error ladder)
│   ├── custom_types.py     common_schema(X): the response_model envelope
│   ├── security.py         JWT issue/decode, OTP generate/hash/compare
│   ├── sms.py              the only module that sends SMS (mock / AWS SNS)
│   ├── auth.py             get_verified_user dependency for protected routes
│   └── validators.py       normalize_mobile (to E.164)
├── utilis/logger.py        logger (stdout; plus a daily file when DEBUG=true)
├── alembic/                migrations
├── tests/                  conftest.py (SQLite + mock SMS) and test_auth.py
├── scripts/pre_pr_checks.sh
├── Dockerfile, docker-compose.yml, .env.example, requirements*.txt, pyproject.toml
└── docs/
```

## A domain folder

| File | Holds | Never holds |
|---|---|---|
| `schema.py` | Pydantic models and field rules | DB access |
| `models.py` | SQLAlchemy tables | FastAPI imports |
| `functions.py` | Logic and DB work; owns `commit()` | `Response`, status codes |
| `routes.py` | Dependencies, one call into `functions.py`, `customResponse` | Queries, rules |

To add a domain (say `stores/`): create the folder with those files, add its router to `ROUTERS` in
`routes.py`, import its models in the root `models.py`, then `alembic revision --autogenerate`.

## The route pattern

```python
@router.get("/stores/{store_id}", response_model=common_schema(StoreSchema))
@handled
def get_store(store_id: int, response: Response, db: Session = Depends(get_db),
              user: User = Depends(get_verified_user)):
    data = functions.get_store(db, user, store_id)
    return customResponse(response, Messages.STORE_FETCHED, data=data)
```

- `response_model=common_schema(X)` documents the envelope and stops unlisted fields from leaking.
- `@handled` is the error ladder in one place: a DB error rolls back and becomes a safe 500, a
  `CustomException` passes through, anything else becomes a safe 500. The detail goes to the log, never
  to the client.
- Every route except register/login/verify/resend/refresh/health depends on **`get_verified_user`**.
  Restrict by role with `user.user_type` (e.g. only `store` users can create products).
- Plain `def` (not `async`): SQLAlchemy and boto3 are synchronous; FastAPI runs these in a thread pool.

## Errors

| Raise | When |
|---|---|
| `CustomException(Messages.X, field=...)` | An expected failure; HTTP code comes from the message |
| `ServerException(Messages.X, error=e)` | Wrapping an unexpected error; logs `e` with its traceback, the client only gets `msg` |
| `TokenExpired()` | Bad, expired or wrong-type token → 403 |

Never put `str(e)` in a response, and never write a message inline: add it to `Messages`.

## Security decisions

| Decision | Why |
|---|---|
| User created only after OTP verify | No accounts for numbers nobody owns |
| OTP stored as keyed HMAC, compared with `hmac.compare_digest` | A DB leak doesn't expose live codes; no timing leaks |
| `secrets` for OTP digits | Not guessable like `random` |
| Attempts cap, resend cooldown, hourly cap | Stops brute force and SMS-cost abuse ("SMS pumping") |
| Newest OTP only, single use, row lock on verify | No replay, no race between two verifies |
| `purpose` on every OTP | A register OTP can't log in, and the other way round |
| `type` claim in JWTs | A refresh token can't be used as an access token |
| Mock SMS refused outside `ENV=local` | A fixed OTP can never reach a server |
| Validation errors never echo the value | Phone numbers and OTPs don't end up in client logs |
| Logs never contain phone numbers, OTPs or tokens | Only events (`auth.otp.sent purpose=login`) and user ids |
| Login answers 404 for unknown numbers | Deliberate trade-off for UX (the app sends the user to register). The hourly cap limits probing for registered numbers. |

## Possible next steps
- A server-side logout / refresh-token revocation list (today logout is client-side).
- Per-IP rate limiting at the gateway (API Gateway / Nginx / Cloudflare) on top of the per-number limits.
- A scheduled job to delete old `otp_requests` rows.
- Store profile fields (shop name, address, GST) in a `stores` domain linked to `users.id`.

## Testing

`env/bin/python -m pytest` runs 25 tests against a temporary SQLite database with the mock SMS, with no
Postgres or AWS needed. They cover both flows, every OTP rule (wrong code, attempts, expiry, single use,
purpose mix-up, cooldown, hourly cap, SMS failure), validation, and tokens (me, refresh, wrong token type).
Every behaviour change should come with a test that fails without it.
