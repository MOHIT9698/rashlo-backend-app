# API reference

Base URL: `http://localhost:8000/api/v1` locally. Every request and response body is JSON.
Interactive docs: `/api/v1/docs` (switched off when `ENV=prod`).

## Response envelope

**Success**
```json
{"status": true, "msg": "<message>", "data": { ... }}
```
| Key | Type | Meaning |
|---|---|---|
| `status` | bool | `true` on success |
| `msg` | string | Message for the user (see the message list at the end) |
| `data` | object | The payload; left out when there is none |

**Error**
```json
{"status": false, "msg": "<message>", "field": "otp"}
```
| Key | Type | Meaning |
|---|---|---|
| `status` | bool | Always `false` |
| `msg` | string | Safe to show to the user. Internal details never appear here. |
| `field` | string | Only when the error belongs to one input, so the app can show it under that input. Validation errors always have it. |

Validation errors (missing field, bad format) are **400** with `msg` = `"<field> <reason>"`, e.g.
`"mobile_number must be a valid mobile number"`. The value you sent is **never** echoed back, because it
may be a phone number or an OTP.

## Common field rules

| Field | Rule |
|---|---|
| `mobile_number` | A 10-digit Indian mobile starting with 6–9 (`9876543210`), or with a country code (`+919876543210`, `919876543210`). Spaces, `-` and brackets are ignored. It is stored and returned in E.164: `+919876543210`. A bare 10-digit number gets `DEFAULT_COUNTRY_CODE`. Other countries: any valid E.164 number with `+`. |
| `first_name`, `last_name` | 1–50 characters, letters, spaces, `.`, `'`, `-`; must start with a letter. Extra spaces are collapsed. |
| `user_type` | `"customer"` or `"store"` |
| `otp` | 4–8 digits (the server sends `OTP_LENGTH`, default 6) |
| `purpose` | `"register"` or `"login"`: which flow the OTP belongs to |

---

## 1. Register: send OTP
`POST /auth/register`

Checks the number isn't registered yet, keeps the details with a new OTP and sends the OTP by SMS.
**The user is not created until the OTP is verified** (step 2: `/auth/verify-otp` with `purpose: "register"`).

**Request**
| Key | Type | Required | Example |
|---|---|---|---|
| `first_name` | string | yes | `"Aman"` |
| `last_name` | string | yes | `"Verma"` |
| `mobile_number` | string | yes | `"9876543210"` |
| `user_type` | `"customer"` \| `"store"` | yes | `"customer"` |

```json
{"first_name": "Aman", "last_name": "Verma", "mobile_number": "9876543210", "user_type": "customer"}
```

**200 OK**
```json
{
  "status": true,
  "msg": "OTP sent successfully.",
  "data": {"sent_to": "+91******3210", "purpose": "register", "expires_in": 300, "resend_in": 30}
}
```
| `data` key | Type | Meaning |
|---|---|---|
| `sent_to` | string | The number the OTP went to, masked, for display ("OTP sent to +91******3210") |
| `purpose` | string | `"register"`; send it back in verify-otp |
| `expires_in` | int | Seconds the OTP stays valid (`OTP_EXPIRY_SECONDS`) |
| `resend_in` | int | Seconds before the app may offer "Resend OTP" (`OTP_RESEND_SECONDS`) |

**Errors**
| HTTP | `msg` | When |
|---|---|---|
| 400 | `<field> <reason>` | Validation failed (bad mobile, name or user type) |
| 409 | This mobile number is already registered. Please log in. (`field: mobile_number`) | Number already has an account |
| 429 | Please wait before requesting another OTP. | Asked again within `OTP_RESEND_SECONDS` |
| 429 | Too many OTP requests. Please try again after some time. | More than `OTP_MAX_PER_HOUR` OTPs to this number in an hour |
| 503 | We couldn't send the OTP right now. Please try again. | SMS provider failed (nothing is saved, so retrying right away is allowed) |

---

## 2. Login: send OTP
`POST /auth/login`

**Request**
| Key | Type | Required | Example |
|---|---|---|---|
| `mobile_number` | string | yes | `"9876543210"` |

**200 OK**: same `data` as register, with `"purpose": "login"`.

**Errors**
| HTTP | `msg` | When |
|---|---|---|
| 400 | `<field> <reason>` | Invalid mobile number |
| 404 | No account found for this mobile number. Please register first. (`field: mobile_number`) | Number not registered; the app should open the register screen |
| 403 | Your account is inactive. Please contact support. | `users.is_active = false` |
| 429 | Please wait before requesting another OTP. / Too many OTP requests. Please try again after some time. | Same limits as register |
| 503 | We couldn't send the OTP right now. Please try again. | SMS provider failed |

---

## 3. Verify OTP (register and login)
`POST /auth/verify-otp`

Checks the OTP for the most recent request of this `purpose`. If it is correct:
- `purpose: "register"`: creates the user from the details sent in step 1 → **201** "Registered successfully."
- `purpose: "login"`: finds the user → **200** "Logged in successfully."

Either way the response has the user and a token pair, so the user is logged in straight after registering.

**Request**
| Key | Type | Required | Example |
|---|---|---|---|
| `mobile_number` | string | yes | `"9876543210"` |
| `otp` | string | yes | `"123456"` |
| `purpose` | `"register"` \| `"login"` | yes | `"register"` |

**201 / 200**
```json
{
  "status": true,
  "msg": "Registered successfully.",
  "data": {
    "access_token": "eyJhbGciOi...",
    "refresh_token": "eyJhbGciOi...",
    "token_type": "Bearer",
    "expires_in": 3600,
    "user": {
      "id": 1,
      "first_name": "Aman",
      "last_name": "Verma",
      "mobile_number": "+919876543210",
      "user_type": "customer",
      "is_active": true,
      "created_at": "2026-11-30T11:44:16.883098Z"
    }
  }
}
```
| `data` key | Type | Meaning |
|---|---|---|
| `access_token` | string | JWT for `Authorization: Bearer <token>` on protected routes |
| `refresh_token` | string | JWT used only with `/auth/refresh-token` (lasts `REFRESH_TOKEN_DAYS`) |
| `token_type` | string | Always `"Bearer"` |
| `expires_in` | int | Seconds until the access token expires (`ACCESS_TOKEN_MINUTES × 60`) |
| `user.id` | int | User id |
| `user.first_name` / `user.last_name` | string | Name |
| `user.mobile_number` | string | E.164 format |
| `user.user_type` | string | `customer` or `store`: use it to choose the customer or store home screen |
| `user.is_active` | bool | Account enabled |
| `user.created_at` | datetime (ISO 8601, UTC) | When the account was created |

**Errors**
| HTTP | `msg` | When |
|---|---|---|
| 400 | `<field> <reason>` | Validation failed |
| 400 | Please request an OTP first. | No OTP for this number + purpose, or it was already used |
| 401 | Invalid OTP! Please try again. (`field: otp`) | Wrong code; counts as one attempt |
| 401 | OTP has expired. Please request a new one. (`field: otp`) | Older than `OTP_EXPIRY_SECONDS` |
| 429 | Too many wrong attempts. Please request a new OTP. | `OTP_MAX_ATTEMPTS` wrong codes; even the right code is refused now |
| 409 | This mobile number is already registered. Please log in. | Register: the number was registered in the meantime |
| 404 | No account found for this mobile number. Please register first. | Login: the account was removed in the meantime |
| 403 | Your account is inactive. Please contact support. | Login: account disabled |

---

## 4. Resend OTP
`POST /auth/resend-otp`

Sends a fresh OTP for a register or login that was already started. The previous OTP stops working.
For register, the details from step 1 are carried over, so the app doesn't need to send them again.

**Request**
| Key | Type | Required | Example |
|---|---|---|---|
| `mobile_number` | string | yes | `"9876543210"` |
| `purpose` | `"register"` \| `"login"` | yes | `"login"` |

**200 OK**: same `data` as register/login.

**Errors**: everything register/login can return, plus
| HTTP | `msg` | When |
|---|---|---|
| 400 | Please request an OTP first. | No pending OTP for this number + purpose (never requested, or already verified) |

---

## 5. Refresh tokens
`POST /auth/refresh-token`

**Request**
| Key | Type | Required |
|---|---|---|
| `refresh_token` | string | yes |

**200 OK**
```json
{"status": true, "msg": "Token refreshed successfully.",
 "data": {"access_token": "...", "refresh_token": "...", "token_type": "Bearer", "expires_in": 3600}}
```

**Errors**
| HTTP | `msg` | When |
|---|---|---|
| 403 | Token Expired | Expired, tampered, an access token sent as the refresh token, or the user no longer exists |
| 403 | Your account is inactive. Please contact support. | Account disabled |

The app should refresh when any call returns **403 "Token Expired"**, and send the user to login if the
refresh fails too.

---

## 6. My profile
`GET /auth/me`. **Header:** `Authorization: Bearer <access_token>`

**200 OK**: `data` is the `user` object described in verify-otp.

**Errors**
| HTTP | `msg` | When |
|---|---|---|
| 401 | Authorization token not provided. | No `Authorization` header |
| 403 | Token Expired | Bad or expired token, or a refresh token used here |
| 403 | Your account is inactive. Please contact support. | Account disabled |

---

## 7. Health
`GET /health` (not under `/api/v1`) → `{"status": "OK"}`

---

## Every message

| Key (`Messages.*`) | HTTP | `msg` |
|---|---|---|
| `OTP_SENT` | 200 | OTP sent successfully. |
| `REGISTER_SUCCESS` | 201 | Registered successfully. |
| `LOGIN_SUCCESS` | 200 | Logged in successfully. |
| `TOKEN_REFRESHED` | 200 | Token refreshed successfully. |
| `PROFILE_FETCHED` | 200 | Profile fetched successfully. |
| `MOBILE_ALREADY_REGISTERED` | 409 | This mobile number is already registered. Please log in. |
| `USER_NOT_FOUND` | 404 | No account found for this mobile number. Please register first. |
| `ACCOUNT_INACTIVE` | 403 | Your account is inactive. Please contact support. |
| `OTP_NOT_REQUESTED` | 400 | Please request an OTP first. |
| `INVALID_OTP` | 401 | Invalid OTP! Please try again. |
| `OTP_EXPIRED` | 401 | OTP has expired. Please request a new one. |
| `OTP_ATTEMPTS_EXCEEDED` | 429 | Too many wrong attempts. Please request a new OTP. |
| `OTP_RESEND_TOO_SOON` | 429 | Please wait before requesting another OTP. |
| `OTP_LIMIT_REACHED` | 429 | Too many OTP requests. Please try again after some time. |
| `SMS_FAILED` | 503 | We couldn't send the OTP right now. Please try again. |
| `TOKEN_NOT_PROVIDED` | 401 | Authorization token not provided. |
| `TOKEN_EXPIRED` | 403 | Token Expired |
| `SOMETHING_WENT_WRONG` | 500 | Something went wrong. Please try again. |
| `DATABASE_ERROR` | 500 | Database error. |

All of them live in `business_logic/constants.py`.
