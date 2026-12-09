# Customer Profile: API guide for the app

This covers every API behind the customer **Profile** screen: the profile card, **My trusted shop**,
**Orders**, **Saved addresses**, and **Delete account**. It also covers the shop search the customer
uses to choose a trusted shop, and the one call a store account makes so customers can find its shop.

Every example response below was produced by the real backend.

---

## 1. Basics

**Base URL:** `{HOST}/api/v1`. Locally that's `http://localhost:8000/api/v1`. The interactive docs are at
`{HOST}/api/v1/docs` (not available in production).

**Auth header** on every call in this guide:
```
Authorization: Bearer <access_token>
```
You get `access_token` and `refresh_token` from `POST /auth/verify-otp` after login or register (see
`docs/API.md` sections 1–5).

**Response envelope.** Every response has this shape:
```json
{"status": true,  "msg": "Profile fetched successfully.", "data": { ... }}
{"status": false, "msg": "Address not found."}
{"status": false, "msg": "address_type Input should be 'home', 'work' or 'other'", "field": "address_type"}
```
- Check `status`: it is `true` on success and `false` on error.
- `msg` is always safe to show to the user, for example in a toast.
- `field` appears only when the error belongs to one input. Show the error under that input.
- `data` is left out when a call returns nothing, such as deletes.

**Errors every call can return**

| HTTP | `msg` | What the app should do |
|---|---|---|
| 401 | Authorization token not provided. | Send the header |
| 403 | Token Expired | Call `POST /auth/refresh-token` with `{"refresh_token": "..."}`, save the new pair, retry once. If refresh also fails, go to login. |
| 403 | Your account is inactive. Please contact support. | Show the message and log out |
| 403 | Only customer accounts can do this. | A `store` account called a customer route. Use the store home screen instead. |
| 400 | `<field> <reason>` | Validation error; show it under `field` |
| 500 | Something went wrong. Please try again. / Database error. | Show it and let the user retry |

**Formats**
- Mobile numbers come back in E.164: `"+919876543210"`. Show them as you like, e.g. `+91 98765 43210`.
- Dates are ISO 8601 in UTC, e.g. `"2026-09-18T10:12:00Z"`. Convert to local time to display.
- `latitude` / `longitude` are decimal degrees.

---

## 2. Which API feeds which part of the screen

| Screen part | API |
|---|---|
| Profile card (avatar initials, name, mobile) | `GET /customer/profile` → `first_name`, `last_name`, `mobile_number` |
| **Edit** button on the card | `PATCH /customer/profile` |
| MY TRUSTED SHOP | `GET /customer/profile` → `trusted_shop`. If `null`, show "Choose your trusted shop · You need one to place orders". |
| Tap "Choose your trusted shop" | `GET /shops/search`, then `PUT /customer/trusted-shop` |
| My orders · "5 orders so far" | `GET /customer/profile` → `my_orders_count` |
| Reorder last order · "FreshMart Grocery · 18 Sep 2026" | `GET /customer/profile` → `last_order.trusted_shop.name`, `last_order.order_date`. Hide the row when `last_order` is `null`. |
| SAVED ADDRESSES list + **Default** badge | `GET /customer/profile` → `addresses` (default first, `is_default`) |
| Address **Edit** / **Delete** | `PATCH` / `DELETE /customer/addresses/{id}` |
| Add new address | `POST /customer/addresses`. Hide or disable it when there are already 3 addresses. |
| Call my shop | `trusted_shop.phone_number`. If `trusted_shop` is `null`, show "Choose a trusted shop first". |
| Delete account | `POST /customer/delete-account/send-otp`, then `POST /customer/delete-account` |

**One call loads the whole screen:** `GET /customer/profile`. After any change, either use the object
that change returned or call `GET /customer/profile` again.

---

## 3. Customer profile

### 3.1 Get profile
`GET /customer/profile`

**200**
```json
{
  "status": true,
  "msg": "Profile fetched successfully.",
  "data": {
    "id": 2,
    "first_name": "Rohit",
    "last_name": "Sharma",
    "mobile_number": "+919876543210",
    "trusted_shop": {
      "id": 1,
      "name": "FreshMart Grocery",
      "phone_number": "+919000000001",
      "full_address": "Shop 4, Model Town, Karnal, Haryana",
      "latitude": 29.69,
      "longitude": 76.99,
      "is_active": true
    },
    "my_orders_count": 1,
    "last_order": {
      "id": 1,
      "trusted_shop": {"id": 1, "name": "FreshMart Grocery"},
      "order_date": "2026-09-18T10:12:00Z"
    },
    "addresses": [
      {"id": 2, "address_type": "work", "full_address": "Plot 9, Sector 3, Karnal",
       "latitude": null, "longitude": null, "is_default": true},
      {"id": 1, "address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana",
       "latitude": 29.6857, "longitude": 76.9905, "is_default": false}
    ]
  }
}
```

A brand-new customer gets:
```json
{"trusted_shop": null, "my_orders_count": 0, "last_order": null, "addresses": []}
```
(The other fields are the same as above.)

| Field | Type | Notes |
|---|---|---|
| `trusted_shop` | Shop \| `null` | `null` → the customer must choose one before ordering. `is_active: false` → the shop is closed for now; suggest choosing another. |
| `my_orders_count` | int | |
| `last_order` | object \| `null` | `null` when there are no orders yet |
| `last_order.trusted_shop` | `{id, name}` \| `null` | The shop **that order** went to. It can differ from the current trusted shop. `null` if that shop no longer exists. |
| `last_order.order_date` | datetime (UTC) | |
| `addresses` | Address[] | Default first. Max 3. |

### 3.2 Edit name
`PATCH /customer/profile`. Send only the fields that change.

```json
{"first_name": "Rohit", "last_name": "Sharma"}
```
| Key | Rule |
|---|---|
| `first_name`, `last_name` | Optional. 1–50 characters: letters, spaces, `.` `'` `-`; must start with a letter. Sending `null` is an error. |

The mobile number can't be changed.

**200**: `"Profile updated successfully."`. `data` is the full profile, the same as 3.1.

**400**: e.g. `{"msg": "last_name may only contain letters, spaces, . ' and -", "status": false, "field": "last_name"}`

---

## 4. Trusted shop

A customer orders from **one** trusted shop. The flow:

```
"Choose your trusted shop"
   → get the phone's location (or use a saved address's latitude/longitude)
   → GET /shops/search  → list of nearby shops, nearest first (search box filters by name)
   → user taps a shop   → PUT /customer/trusted-shop {shop_id}
   → back to profile    → trusted_shop is set
```

### 4.1 Search nearby shops
`GET /shops/search?latitude=29.6857&longitude=76.9905&radius_km=5&q=fresh&limit=20&offset=0`

| Query | Required | Default | Rule |
|---|---|---|---|
| `latitude` | yes | – | −90 to 90 |
| `longitude` | yes | – | −180 to 180 |
| `radius_km` | no | 5 | Greater than 0, up to 25 |
| `q` | no | – | Part of the shop name; case-insensitive; max 100 characters. Use it for the search box. |
| `limit` | no | 20 | 1–50 |
| `offset` | no | 0 | For paging: next page = `offset + limit` while `offset + limit < total` |

**200**
```json
{
  "status": true,
  "msg": "Shops fetched successfully.",
  "data": {
    "items": [
      {
        "id": 1,
        "name": "FreshMart Grocery",
        "phone_number": "+919000000001",
        "full_address": "Shop 4, Model Town, Karnal, Haryana",
        "latitude": 29.69,
        "longitude": 76.99,
        "is_active": true,
        "distance_km": 0.48
      }
    ],
    "total": 1
  }
}
```
- Only open (`is_active: true`) shops are returned, nearest first.
- `distance_km` is the straight-line distance (2 decimals), not the road distance. Show it as "0.5 km away".
- An empty `items` list means no shops in range. Suggest a bigger `radius_km` (up to 25) or a different location.
- If the user denies location access, use a saved address's `latitude`/`longitude`. Addresses without
  coordinates can't be used for search.

### 4.2 Shop details
`GET /shops/{shop_id}`

**200**: `"Shop fetched successfully."` with the shop object (same fields as search, without `distance_km`).
**404**: `"Shop not found."` (no such shop, or it is closed).

### 4.3 Choose or change the trusted shop
`PUT /customer/trusted-shop`
```json
{"shop_id": 1}
```
**200**: `"Trusted shop saved successfully."`. `data` is the chosen shop:
```json
{
  "status": true,
  "msg": "Trusted shop saved successfully.",
  "data": {"id": 1, "name": "FreshMart Grocery", "phone_number": "+919000000001",
           "full_address": "Shop 4, Model Town, Karnal, Haryana",
           "latitude": 29.69, "longitude": 76.99, "is_active": true}
}
```
Calling it again with a different `shop_id` replaces the trusted shop.

**404**: `"Shop not found."`. The shop doesn't exist or is closed; refresh the search.

### 4.4 Remove the trusted shop
`DELETE /customer/trusted-shop`

**200**: `{"status": true, "msg": "Trusted shop removed successfully."}`

---

## 5. Saved addresses

Rules the UI should follow:
- **Max 3 addresses.** Hide or disable "Add new address" when there are 3. The server also refuses a 4th.
- `address_type` is one of `home`, `work`, `other`. Show it as the address title (Home / Work / Other).
  A type can repeat.
- **Exactly one default** whenever there is at least one address:
  - The first address added is automatically the default.
  - Sending `is_default: true` (on add or edit) moves the default to that address. The old one loses it.
  - Deleting the default makes the oldest remaining address the default.
  - You can't switch the default off directly. Make another address the default instead.
- `latitude` and `longitude` are optional but go **together**: send both or neither. Send them when
  you have a map pin; they let the address be used for shop search.

**Address object**
```json
{"id": 1, "address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana",
 "latitude": 29.6857, "longitude": 76.9905, "is_default": true}
```

### 5.1 List
`GET /customer/addresses`. Default first, then oldest first.

**200**
```json
{
  "status": true,
  "msg": "Addresses fetched successfully.",
  "data": [
    {"id": 2, "address_type": "work", "full_address": "Plot 9, Sector 3, Karnal",
     "latitude": null, "longitude": null, "is_default": true},
    {"id": 1, "address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana",
     "latitude": 29.6857, "longitude": 76.9905, "is_default": false}
  ]
}
```

### 5.2 Add
`POST /customer/addresses`
```json
{
  "address_type": "home",
  "full_address": "House 12, Nissing Road, Karnal, Haryana",
  "latitude": 29.6857,
  "longitude": 76.9905,
  "is_default": false
}
```
| Key | Required | Rule |
|---|---|---|
| `address_type` | yes | `home` \| `work` \| `other` |
| `full_address` | yes | 5–500 characters; extra spaces are trimmed |
| `latitude`, `longitude` | no | Both or neither |
| `is_default` | no | Default `false`. Ignored for the first address, which is always the default. |

**201**: `"Address added successfully."`. `data` is the new address.
```json
{
  "status": true,
  "msg": "Address added successfully.",
  "data": {"id": 1, "address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana",
           "latitude": 29.6857, "longitude": 76.9905, "is_default": true}
}
```

### 5.3 Edit
`PATCH /customer/addresses/{id}`. Send only the fields that change; the keys are the same as for Add.

```json
{"full_address": "Flat 4, Sector 6, Karnal"}
```
```json
{"is_default": true}
```
**200**: `"Address updated successfully."`. `data` is the updated address.

### 5.4 Delete
`DELETE /customer/addresses/{id}`

**200**: `{"status": true, "msg": "Address deleted successfully."}`. Reload the list, because the
default may have moved to another address.

### Address errors

| HTTP | `msg` | When |
|---|---|---|
| 400 | You can save up to 3 addresses. Delete one to add another. | Adding a 4th |
| 400 | Set another address as default instead. (`field: is_default`) | `is_default: false` on the default address |
| 400 | address_type Input should be 'home', 'work' or 'other' (`field: address_type`) | Wrong type |
| 400 | full_address String should have at least 5 characters (`field: full_address`) | Too short |
| 400 | latitude and longitude must be sent together | Only one coordinate sent |
| 404 | Address not found. | Wrong id, or not this customer's address |

---

## 6. Delete account

Deletion is permanent and needs an OTP sent to the account's own mobile number.

```
Profile → "Delete account"
  → confirm dialog ("This permanently deletes your account, addresses and trusted shop.")
  → POST /customer/delete-account/send-otp      (SMS goes to the account's number)
  → OTP screen (show sent_to, countdown from resend_in)
  → POST /customer/delete-account {otp}
  → 200: clear tokens and local data, go to the welcome / login screen
```

### 6.1 Send the OTP
`POST /customer/delete-account/send-otp` (no body)

**200**
```json
{
  "status": true,
  "msg": "OTP sent successfully.",
  "data": {"sent_to": "+91******3210", "purpose": "delete_account", "expires_in": 300, "resend_in": 30}
}
```
- `sent_to`: the masked number to show ("OTP sent to +91******3210").
- `expires_in`: seconds the OTP is valid.
- `resend_in`: seconds before **Resend** can be tapped. To resend, call this same endpoint again.

| HTTP | `msg` | When |
|---|---|---|
| 429 | Please wait before requesting another OTP. | Resend tapped before `resend_in` ran out |
| 429 | Too many OTP requests. Please try again after some time. | Hourly OTP limit for this number |
| 503 | We couldn't send the OTP right now. Please try again. | SMS provider failed |

### 6.2 Confirm and delete
`POST /customer/delete-account`
```json
{"otp": "123456"}
```
**200**
```json
{"status": true, "msg": "Your account has been deleted permanently."}
```
After this, the old tokens return **403 "Token Expired"** and refreshing fails too. Clear everything
and go to the welcome screen. The same number can register again later as a new account.

| HTTP | `msg` | When |
|---|---|---|
| 400 | Please request an OTP first. | `send-otp` wasn't called, or that OTP was already used |
| 401 | Invalid OTP! Please try again. (`field: otp`) | Wrong code |
| 401 | OTP has expired. Please request a new one. (`field: otp`) | Too late; resend |
| 429 | Too many wrong attempts. Please request a new OTP. | Too many wrong codes; resend |
| 400 | otp String should match pattern '^\d{4,8}$' (`field: otp`) | Not 4–8 digits |

**What is deleted:** the account, the saved addresses, the trusted shop choice and the OTP history.
Past orders stay with the shop for its records, with nothing linking them to the person.

> The delete-account OTP works only here. `/auth/verify-otp` refuses it, so it can't be used to log in.

---

## 7. Store accounts: set up the shop (for the store app)

A shop appears in customer search only after its store account saves it **with a location**. These
calls need a `store` account; a customer account gets **403 "Only store accounts can do this."**

### Get my shop
`GET /shops/mine`. **200** with the shop. **404** `"You haven't set up your shop yet."` → show the setup form.

### Create or update my shop
`PUT /shops/mine`. The first call creates the shop; later calls replace its details.
```json
{
  "name": "FreshMart Grocery",
  "full_address": "Shop 4, Model Town, Karnal, Haryana",
  "latitude": 29.69,
  "longitude": 76.99,
  "phone_number": "9000000001",
  "is_active": true
}
```
| Key | Required | Rule |
|---|---|---|
| `name` | yes | 2–100 characters |
| `full_address` | yes | 5–500 characters |
| `latitude`, `longitude` | yes | The shop's map pin |
| `phone_number` | no | Shown to customers for "Call my shop". Defaults to the account's mobile. |
| `is_active` | no | Default `true`. `false` hides the shop from search (e.g. closed for holidays). |

**200**
```json
{
  "status": true,
  "msg": "Shop saved successfully.",
  "data": {"id": 1, "name": "FreshMart Grocery", "phone_number": "+919000000001",
           "full_address": "Shop 4, Model Town, Karnal, Haryana",
           "latitude": 29.69, "longitude": 76.99, "is_active": true}
}
```

---

## 8. All endpoints in this flow

| Method | Path | Account | Purpose |
|---|---|---|---|
| GET | `/customer/profile` | customer | Whole profile screen |
| PATCH | `/customer/profile` | customer | Edit first / last name |
| GET | `/customer/addresses` | customer | List addresses |
| POST | `/customer/addresses` | customer | Add an address (max 3) |
| PATCH | `/customer/addresses/{id}` | customer | Edit an address / make it the default |
| DELETE | `/customer/addresses/{id}` | customer | Delete an address |
| GET | `/shops/search` | any | Nearby shops, nearest first |
| GET | `/shops/{shop_id}` | any | One shop |
| PUT | `/customer/trusted-shop` | customer | Choose / change the trusted shop |
| DELETE | `/customer/trusted-shop` | customer | Remove the trusted shop |
| POST | `/customer/delete-account/send-otp` | customer | Delete account, step 1 |
| POST | `/customer/delete-account` | customer | Delete account, step 2 |
| GET | `/shops/mine` | store | The store's own shop |
| PUT | `/shops/mine` | store | Create / update the store's shop |
| POST | `/auth/refresh-token` | – | New tokens when a call returns 403 "Token Expired" |

## 9. Not available yet
- **My orders list** and **Reorder**: the profile already returns `my_orders_count` and `last_order`;
  the order list and reorder APIs come with ordering.
- **Notification toggles** (Order updates, Offers and news): no API yet.
- **Changing the mobile number**: not supported.
