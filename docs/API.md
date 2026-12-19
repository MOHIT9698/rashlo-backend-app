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
| `field` | string | Only when the error belongs to one input, so the app can show it under that input. Validation errors have it, except a rule across two fields (e.g. `"latitude and longitude must be sent together"`), whose message names both. |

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
| `purpose` | `"register"` or `"login"`: which flow the OTP belongs to. (`"delete_account"` OTPs exist too, but only the delete-account routes take them.) |
| `latitude` / `longitude` | Decimal degrees: −90..90 / −180..180 |
| `full_address` | 5–500 characters; extra spaces are collapsed |
| `address_type` | `"home"`, `"work"` or `"other"` |

**Roles.** Routes marked **Customer** need a `customer` account and answer **403 "Only customer accounts
can do this."** otherwise; routes marked **Store** need a `store` account (**403 "Only store accounts can
do this."**). These routes also return the token errors listed in section 6.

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
    "expires_in": 1296000,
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
 "data": {"access_token": "...", "refresh_token": "...", "token_type": "Bearer", "expires_in": 1296000}}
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

## 7. Customer profile
`GET /customer/profile` (**Customer**)

Everything the profile screen shows, in one call.

**200 OK**
```json
{"status": true, "msg": "Profile fetched successfully.", "data": {
  "id": 1, "first_name": "Rohit", "last_name": "Sharma", "mobile_number": "+919876543210",
  "trusted_shop": {"id": 3, "name": "FreshMart Grocery", "phone_number": "+919000000001",
                   "full_address": "Model Town, Karnal", "latitude": 29.69, "longitude": 76.99, "is_active": true},
  "my_orders_count": 5,
  "last_order": {"id": 42, "trusted_shop": {"id": 3, "name": "FreshMart Grocery"},
                 "order_date": "2026-09-18T10:12:00Z"},
  "addresses": [{"id": 7, "address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana",
                 "latitude": null, "longitude": null, "is_default": true}]
}}
```
| `data` key | Type | Meaning |
|---|---|---|
| `trusted_shop` | shop \| null | The shop the customer orders from. `null`: show "Choose your trusted shop"; they need one to order. `is_active: false` means the shop has closed for now. |
| `my_orders_count` | int | Orders placed so far |
| `last_order` | object \| null | `null` when there are no orders. `trusted_shop` inside is the shop **that order** went to (it can differ from the current trusted shop), `null` if that shop no longer exists. `order_date` is ISO 8601 UTC. |
| `addresses` | list | Saved addresses, default first (same objects as section 9) |

`PATCH /customer/profile` (**Customer**) edits the name. Send only what changes:
`{"first_name": "Rohit"}`, `{"last_name": "Sharma"}` or both (same rules as register). The mobile number
can't be changed here. **200 OK** `"Profile updated successfully."` with the same `data` as GET.

---

## 8. Find shops
`GET /shops/search?latitude=29.6857&longitude=76.9905` (any signed-in user)

Active shops within a radius of a point, **nearest first**. Send the phone's location, or the
coordinates of a saved address.

| Query | Type | Required | Default | Rule |
|---|---|---|---|---|
| `latitude`, `longitude` | float | yes | – | The point to search around |
| `radius_km` | float | no | `SHOP_SEARCH_DEFAULT_RADIUS_KM` (5) | > 0 and ≤ `SHOP_SEARCH_MAX_RADIUS_KM` (25) |
| `q` | string | no | – | Part of the shop name, case-insensitive, ≤ 100 chars |
| `verified_only` | bool | no | `false` | Only shops that take orders in the app |
| `limit` / `offset` | int | no | 20 / 0 | `limit` 1–50 |

**200 OK**
```json
{"status": true, "msg": "Shops fetched successfully.", "data": {
  "items": [{"id": 3, "name": "FreshMart Grocery", "phone_number": "+919000000001",
             "full_address": "Model Town, Karnal", "latitude": 29.69, "longitude": 76.99,
             "verified": true, "delivery_radius_km": 5.0, "open_now": true, "categories_served": [],
             "is_active": true, "distance_km": 0.52, "delivers_here": true}],
  "total": 1}}
```
`distance_km` is straight-line distance (2 decimals), not road distance. `delivers_here` is true when the
point is inside the shop's `delivery_radius_km`. `total` counts every match, for paging.

`GET /shops/nearest?latitude=…&longitude=…[&verified_only=true]` returns the single closest active shop
within `SHOP_SEARCH_MAX_RADIUS_KM` (same object as a search item), or **404 "No shop found near you."**

`GET /shops/{shop_id}` returns one active shop (same object without `distance_km`), or
**404 "Shop not found."**

### A store's own shop
`GET /shops/mine` and `PUT /shops/mine` (**Store**). A store account must set up its shop, with a
location, before customers can find it.

| Key | Type | Required | Rule |
|---|---|---|---|
| `name` | string | yes | 2–100 characters |
| `full_address` | string | yes | 5–500 characters |
| `latitude`, `longitude` | float | yes | The shop's location; used by search |
| `phone_number` | string | no | Defaults to the account's mobile. Same rules as `mobile_number`. |
| `is_active` | bool | no | Default `true`; `false` hides the shop from search and from being chosen |

`PUT` creates the shop the first time and replaces its details after that. **200 OK**
`"Shop saved successfully."` with the shop. `GET /shops/mine` before one exists: **404 "You haven't set up
your shop yet."**

---

## 9. Saved addresses (Customer)

| Method | Path | Body | Success |
|---|---|---|---|
| GET | `/customer/addresses` | – | 200, list, default first |
| POST | `/customer/addresses` | `address_type`, `full_address`, optional `latitude` + `longitude`, optional `is_default` | **201** `"Address added successfully."`, the address |
| PATCH | `/customer/addresses/{id}` | Any of the same keys; only what changes | 200 `"Address updated successfully."`, the address |
| DELETE | `/customer/addresses/{id}` | – | 200 `{"status": true, "msg": "Address deleted successfully."}` |

```json
{"address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana",
 "latitude": 29.6857, "longitude": 76.9905, "is_default": true}
```

Rules:
- At most **3** addresses (`MAX_CUSTOMER_ADDRESSES`). A type can repeat (two `home`s are allowed).
- There is always exactly one default while any address exists. The first address becomes the default;
  `is_default: true` on add or update moves the default to that address. Deleting the default makes the
  oldest remaining address the default.
- `latitude` and `longitude` go together: send both or neither.

**Errors**
| HTTP | `msg` | When |
|---|---|---|
| 400 | You can save up to 3 addresses. Delete one to add another. | Adding a 4th |
| 400 | Set another address as default instead. (`field: is_default`) | `is_default: false` on the default address |
| 400 | `<field> <reason>` | Validation, e.g. `address_type` not home/work/other, only one coordinate, `full_address` null |
| 404 | Address not found. | No such address, or it belongs to someone else |

---

## 10. Trusted shop (Customer)

`PUT /customer/trusted-shop` with `{"shop_id": 3}` chooses the shop to order from, or changes it. The shop
must exist and be active (find it with section 8). **200 OK** `"Trusted shop saved successfully."` with the
shop. **404 "Shop not found."** otherwise.

`DELETE /customer/trusted-shop` removes it: **200** `"Trusted shop removed successfully."`

If a shop's owner deletes their account, customers who trusted it go back to having none.

---

## 11. Delete account (Customer)

Two steps, so a stolen or forgotten-open phone can't delete an account with one tap.

1. `POST /customer/delete-account/send-otp` (no body) sends an OTP to the account's own number.
   **200 OK** is the same `data` as register/login, with `purpose: "delete_account"`. Call it again to
   resend; the cooldown and hourly cap from section 1 apply.
2. `POST /customer/delete-account` with `{"otp": "123456"}`.
   **200 OK** `{"status": true, "msg": "Your account has been deleted permanently."}`

What deleting does, in one transaction: removes the user, their addresses, their trusted shop and every OTP
row for their number. Their **orders stay with the shops** for the shops' records, with `customer_id`
cleared so nothing points to the person. The access and refresh tokens stop working at once (**403 Token
Expired**); the app should clear them and go to the welcome screen. The number can register again later
as a new account.

**Errors**: the OTP errors from section 3 (`Please request an OTP first.`, `Invalid OTP! Please try again.`,
`OTP has expired. Please request a new one.`, `Too many wrong attempts. Please request a new OTP.`).
A `delete_account` OTP sent to `/auth/verify-otp` or `/auth/resend-otp` is refused with
**400 "purpose must be register or login"**: it can never log anyone in.

---

## 12. Adding shops and orders

Adding a local shop (`POST /shops`), the shop fields `verified`, `delivery_radius_km`, `open_now` and
`categories_served`, and every order endpoint (customer: create, history, detail, cancel; store: incoming
orders, accept with prices, status) are documented with request rules, real responses and errors in
[FRONTEND_CUSTOMER_PROFILE.md](FRONTEND_CUSTOMER_PROFILE.md) sections 4.5, 6 and 8.

Deleting an account (section 11) is also refused with **400 "You have orders in progress…"** while an
order is `placed`, `accepted`, `out_for_delivery` or `ready_for_pickup`, and afterwards the kept orders lose their delivery
address and note too.

---

## 13. Health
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
| `PROFILE_UPDATED` | 200 | Profile updated successfully. |
| `ACCOUNT_DELETED` | 200 | Your account has been deleted permanently. |
| `ADDRESSES_FETCHED` | 200 | Addresses fetched successfully. |
| `ADDRESS_ADDED` | 201 | Address added successfully. |
| `ADDRESS_UPDATED` | 200 | Address updated successfully. |
| `ADDRESS_DELETED` | 200 | Address deleted successfully. |
| `SHOPS_FETCHED` | 200 | Shops fetched successfully. |
| `SHOP_FETCHED` | 200 | Shop fetched successfully. |
| `SHOP_SAVED` | 200 | Shop saved successfully. |
| `TRUSTED_SHOP_SET` | 200 | Trusted shop saved successfully. |
| `TRUSTED_SHOP_REMOVED` | 200 | Trusted shop removed successfully. |
| `SHOP_ADDED` | 201 | Shop added successfully. |
| `ORDER_PLACED` | 201 | Order placed successfully. |
| `ORDERS_FETCHED` | 200 | Orders fetched successfully. |
| `ORDER_FETCHED` | 200 | Order fetched successfully. |
| `ORDER_CANCELLED` | 200 | Order cancelled successfully. |
| `ORDER_ACCEPTED` | 200 | Order accepted successfully. |
| `ORDER_STATUS_UPDATED` | 200 | Order status updated successfully. |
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
| `CUSTOMERS_ONLY` | 403 | Only customer accounts can do this. |
| `STORES_ONLY` | 403 | Only store accounts can do this. |
| `ADDRESS_NOT_FOUND` | 404 | Address not found. |
| `ADDRESS_LIMIT_REACHED` | 400 | You can save up to 3 addresses. Delete one to add another. |
| `DEFAULT_ADDRESS_REQUIRED` | 400 | Set another address as default instead. |
| `SHOP_NOT_FOUND` | 404 | Shop not found. |
| `SHOP_NOT_SET_UP` | 404 | You haven't set up your shop yet. |
| `SHOP_ALREADY_LISTED` | 409 | This shop is already listed. Search for it instead. |
| `SHOP_ADD_LIMIT_REACHED` | 400 | You can add up to 5 shops. |
| `TRUSTED_SHOP_REQUIRED` | 400 | Choose your trusted shop before placing an order. |
| `SHOP_NOT_ON_APP` | 400 | This shop isn't taking orders on Rashloo yet. Please choose another shop. |
| `SHOP_CLOSED` | 400 | Your trusted shop isn't taking orders right now. Please try again later. |
| `OUTSIDE_DELIVERY_AREA` | 400 | This address is outside the shop's delivery area. |
| `ORDER_NOT_FOUND` | 404 | Order not found. |
| `ORDER_CANNOT_CANCEL` | 400 | This order can no longer be cancelled. |
| `INVALID_STATUS_CHANGE` | 400 | This order can't move to that status. |
| `ORDER_PRICES_REQUIRED` | 400 | Give a price for every item in the order. |
| `ADDRESS_REQUIRED` | 400 | Choose a delivery address. |
| `PICKUP_NO_ADDRESS` | 400 | Pickup orders don't take a delivery address or time. |
| `PICKUP_NO_DELIVERY_FEE` | 400 | Pickup orders have no delivery fee. |
| `NO_SHOP_NEARBY` | 404 | No shop found near you. |
| `ACTIVE_ORDERS_EXIST` | 400 | You have orders in progress. You can delete your account once they are delivered or cancelled. |
| `SOMETHING_WENT_WRONG` | 500 | Something went wrong. Please try again. |
| `DATABASE_ERROR` | 500 | Database error. |

All of them live in `business_logic/constants.py`.
