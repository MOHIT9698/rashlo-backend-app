# Register and login flows

Both flows have the same two steps: **ask for an OTP**, then **verify it**. `purpose` says which flow an OTP
belongs to, so a register OTP can never be used to log in, and a login OTP can never be used to register.

## Register

```
App                                   Backend                                  DB / SMS
 │ POST /auth/register                  │                                          │
 │ {first_name, last_name,              │ mobile already a user? ──yes──► 409       │
 │  mobile_number, user_type} ────────► │ cooldown / hourly limit ok?              │
 │                                      │ new OTP, store HMAC + details ─────────► otp_requests
 │                                      │ send SMS ──────────────────────────────► SNS (or mock)
 │ ◄──── 200 OTP sent {sent_to, ...}    │                                          │
 │                                      │                                          │
 │ POST /auth/verify-otp                │                                          │
 │ {mobile_number, otp,                 │ newest OTP for (mobile, register)        │
 │  purpose:"register"} ──────────────► │ not used? not expired? attempts left?    │
 │                                      │ code matches?  no → attempts+1, 401      │
 │                                      │ mark verified, create user ────────────► users
 │ ◄──── 201 Registered {user, tokens}  │                                          │
```

1. The user fills in **first name, last name, mobile number and user type** (`customer` or `store`).
2. `POST /auth/register` checks the number isn't registered, then sends an OTP. The details are kept on the
   OTP row (`otp_requests.payload`). **No user is created yet**, so an unverified number never becomes an
   account.
3. The user types the OTP. `POST /auth/verify-otp` with `purpose: "register"` checks it and **creates the
   user**.
4. The response has the user and tokens, so the user is logged in straight away. The app picks the home
   screen from `user.user_type`.

## Login

```
App                                   Backend
 │ POST /auth/login {mobile_number} ─►  │ user exists? no → 404 (go to register)
 │                                      │ active? no → 403
 │                                      │ new OTP → SMS
 │ ◄──── 200 OTP sent                   │
 │ POST /auth/verify-otp                │
 │ {mobile_number, otp,                 │ same OTP checks as register
 │  purpose:"login"} ────────────────►  │ set last_login_at
 │ ◄──── 200 Logged in {user, tokens}   │
```

1. The user enters their **mobile number**.
2. `POST /auth/login`: an unknown number gets **404** and the app should offer registration. Otherwise an
   OTP is sent.
3. `POST /auth/verify-otp` with `purpose: "login"` gives the user and tokens.

## OTP rules

| Rule | Setting (default) | What happens |
|---|---|---|
| Length | `OTP_LENGTH` (6) | Random digits from a cryptographic generator (`secrets`) |
| Expiry | `OTP_EXPIRY_SECONDS` (300 = 5 min) | After that: 401 "OTP has expired…" |
| Wrong attempts | `OTP_MAX_ATTEMPTS` (5) | Each wrong code adds one. At the limit even the right code is refused (429) until a new OTP is requested |
| Resend cooldown | `OTP_RESEND_SECONDS` (30) | A new OTP for the same number + purpose within this time: 429 "Please wait…" |
| Hourly cap | `OTP_MAX_PER_HOUR` (5) | OTPs per number per rolling hour, both purposes together. Stops SMS-cost abuse |
| Single use | – | A verified OTP cannot be used again ("Please request an OTP first.") |
| Newest only | – | Asking again (register/login/resend) replaces the previous code; only the newest one works |
| Storage | – | Only `HMAC-SHA256(SECRET_KEY, mobile:code)` is stored, never the code itself |
| Concurrency | – | The OTP row is locked (`SELECT … FOR UPDATE`) while verifying, so two parallel requests can't both use one code |
| SMS failure | – | The OTP row is rolled back and the app gets 503, so the user can retry straight away without hitting the cooldown |

## Dummy OTP (local)

`SMS_PROVIDER=mock` + `OTP_MOCK_CODE=123456`: no SMS is sent and every OTP is `123456`. All the rules
above still apply (expiry, attempts, cooldown), so the app behaves exactly as it will with real SMS.
The mock only works with `ENV=local`; on any other `ENV` the app won't start.

## Tokens

| Token | Lifetime | Used for |
|---|---|---|
| Access | `ACCESS_TOKEN_MINUTES` (21600 = 15 days) | `Authorization: Bearer …` on protected routes (`/auth/me`, future routes) |
| Refresh | `REFRESH_TOKEN_DAYS` (30) | Only `POST /auth/refresh-token`, which returns a new pair |

Both are HS256 JWTs signed with `SECRET_KEY`. Claims: `sub` (user id), `user_type`, `type`
(`access`/`refresh`), `iat`, `exp`, `jti`. The `type` claim is checked, so a refresh token is refused as
an access token and the other way round.

**Suggested app behaviour:** keep both tokens in secure storage. On a **403 "Token Expired"**, call refresh
once and retry. If refresh fails too, go to the login screen. Logout is client-side: delete the tokens.
