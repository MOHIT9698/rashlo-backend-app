# Customer app: profile, shops and orders (API guide)

This covers the customer **Profile** screen (profile card, **My trusted shop**, **Orders**, **Saved
addresses**, **Delete account**), finding or **adding a shop**, and **placing orders**: create order,
order history and single order detail. It also covers the store-app calls that set up a shop and handle
its orders (accept with prices, out for delivery, delivered).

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
`docs/API.md` sections 1–5). The **access token lasts 15 days** (`expires_in: 1296000` seconds) and the
refresh token 30 days, so a customer who opens the app at least once a month stays signed in.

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
| My orders · "5 orders so far" | `GET /customer/profile` → `my_orders_count`. Tap → order history `GET /customer/orders` (section 6.2) |
| Reorder last order · "FreshMart Grocery · 18 Sep 2026" | `GET /customer/profile` → `last_order.trusted_shop.name`, `last_order.order_date`. Hide the row when `last_order` is `null`. Tap → `GET /customer/orders/{last_order.id}`, put its `items` in the cart, then `POST /customer/orders` (section 6.5). |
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
      "full_address": "Main Road, Nissing, Karnal",
      "latitude": 29.6875,
      "longitude": 76.9932,
      "verified": true,
      "delivery_radius_km": 5.0,
      "open_now": true,
      "categories_served": ["atta", "oil", "spices"],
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
| `trusted_shop` | Shop \| `null` | `null` → the customer must choose one before ordering. Shop fields: section 4. |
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
   → GET /shops/search  → all nearby shops, nearest first (search box filters by name)
     or GET /shops/nearest → just the single closest shop (e.g. "Suggested for you")
   → user taps a shop   → PUT /customer/trusted-shop {shop_id}
   → back to profile    → trusted_shop is set
   (shop not in the list? → "Add your shop" → POST /shops, section 4.5)
```

**Shop object** (used everywhere a shop appears)

| Field | Type | Meaning |
|---|---|---|
| `id` | int | |
| `name`, `full_address` | string | |
| `phone_number` | string \| `null` | For "Call my shop". `null` for a customer-added shop with no number. |
| `latitude`, `longitude` | float | Map pin |
| `verified` | bool | `true`: the shop's owner is on Rashloo and **takes orders in the app**. `false`: a local shop a customer added; it can be the trusted shop, but **orders to it are refused** until its owner joins. Show a "Not on Rashloo yet" badge. |
| `delivery_radius_km` | float | How far the shop delivers |
| `open_now` | bool | `false`: the shop takes no new orders right now. Show "Closed now". |
| `categories_served` | string[] | Catalog category ids the shop sells, e.g. `["atta", "oil", "spices"]` |
| `is_active` | bool | `false`: hidden from search |

### 4.1 Search nearby shops
`GET /shops/search?latitude=29.6857&longitude=76.9905&radius_km=5&q=fresh&limit=20&offset=0`

| Query | Required | Default | Rule |
|---|---|---|---|
| `latitude` | yes | – | −90 to 90 |
| `longitude` | yes | – | −180 to 180 |
| `radius_km` | no | 5 | Greater than 0, up to 25 |
| `q` | no | – | Part of the shop name; case-insensitive; max 100 characters. Use it for the search box. |
| `verified_only` | no | `false` | `true`: only shops that take orders in the app (`verified: true`) |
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
        "full_address": "Main Road, Nissing, Karnal",
        "latitude": 29.6875,
        "longitude": 76.9932,
        "verified": true,
        "delivery_radius_km": 5.0,
        "open_now": true,
        "categories_served": ["atta", "oil", "spices"],
        "is_active": true,
        "distance_km": 0.33,
        "delivers_here": true
      },
      {
        "id": 2,
        "name": "Sharma Kirana",
        "phone_number": null,
        "full_address": "Old Bazaar, Karnal",
        "latitude": 29.6905,
        "longitude": 76.989,
        "verified": false,
        "delivery_radius_km": 5.0,
        "open_now": true,
        "categories_served": ["atta"],
        "is_active": true,
        "distance_km": 0.56,
        "delivers_here": true
      }
    ],
    "total": 2
  }
}
```
- Only open (`is_active: true`) shops are returned, nearest first.
- `distance_km` is the straight-line distance (2 decimals), not the road distance. Show it as "0.5 km away".
- `delivers_here`: `true` when the searched point is inside the shop's `delivery_radius_km`. When it's
  `false` the shop can still be chosen, but only **pickup** orders will work from that location.
- An empty `items` list means no shops in range. Suggest a bigger `radius_km` (up to 25) or a different location.
- If the user denies location access, use a saved address's `latitude`/`longitude`. Addresses without
  coordinates can't be used for search.

### 4.1b Nearest shop
`GET /shops/nearest?latitude=29.6857&longitude=76.9905&verified_only=true`

The single closest open shop within 25 km. Same query rules as search for `latitude`, `longitude` and
`verified_only` (use `verified_only=true` to suggest a shop the customer can actually order from).

**200**: `"Shop fetched successfully."`, `data` is one shop object with `distance_km` and `delivers_here`.
**404**: `"No shop found near you."`. Nothing within 25 km: offer "Add your shop" (4.5).

### 4.2 Shop details
`GET /shops/{shop_id}`

**200**: `"Shop fetched successfully."` with the shop object (same fields as search, without `distance_km` and `delivers_here`).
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
           "full_address": "Main Road, Nissing, Karnal", "latitude": 29.6875, "longitude": 76.9932,
           "verified": true, "delivery_radius_km": 5.0, "open_now": true,
           "categories_served": ["atta", "oil", "spices"], "is_active": true}
}
```
Calling it again with a different `shop_id` replaces the trusted shop.

**404**: `"Shop not found."`. The shop doesn't exist or is closed; refresh the search.

### 4.4 Remove the trusted shop
`DELETE /customer/trusted-shop`

**200**: `{"status": true, "msg": "Trusted shop removed successfully."}`

### 4.5 Add a local shop
`POST /shops` (customer accounts only)

For when the customer's shop isn't in the search results. The new shop starts **unverified**
(`verified: false`). The customer can choose it as their trusted shop, but **it can't take orders**
in the app until its owner joins Rashloo. Tell the user this before they submit.

```json
{
  "name": "Sharma Kirana",
  "full_address": "Old Bazaar, Karnal",
  "latitude": 29.6905,
  "longitude": 76.9890,
  "phone_number": "9812345678",
  "categories_served": ["atta"]
}
```
| Key | Required | Rule |
|---|---|---|
| `name` | yes | 2–100 characters |
| `full_address` | yes | 5–500 characters |
| `latitude`, `longitude` | yes | The shop's map pin |
| `phone_number` | no | Same rules as `mobile_number` |
| `categories_served` | no | Up to 50 category ids |

**201**
```json
{
  "status": true,
  "msg": "Shop added successfully.",
  "data": {"id": 2, "name": "Sharma Kirana", "phone_number": null, "full_address": "Old Bazaar, Karnal",
           "latitude": 29.6905, "longitude": 76.989, "verified": false, "delivery_radius_km": 5.0,
           "open_now": true, "categories_served": ["atta"], "is_active": true}
}
```
Then call `PUT /customer/trusted-shop` with its `id` if the user wants it as their trusted shop.

| HTTP | `msg` | When |
|---|---|---|
| 409 | This shop is already listed. Search for it instead. (`field: name`) | A shop with the same name (any case) exists within 100 m |
| 400 | You can add up to 5 shops. | This customer already added 5 shops |
| 403 | Only customer accounts can do this. | A store account called it |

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

## 6. Orders

The customer orders from their **trusted shop**, and picks how they get it:

- **Delivery** (`fulfillment_type: "delivery"`, the default): to one of their **saved addresses**, in a
  time slot: `asap` (default), `afternoon` or `evening`.
- **Pickup** (`fulfillment_type: "pickup"`): the customer collects it from the shop. No address, no slot,
  no delivery fee, and the shop's delivery radius doesn't apply.

The cart has no prices: **the shop prices every item when it accepts** the order, so prices and totals
are `null` until then. Payment: `cash_on_delivery` (cash to the rider, or at the counter for pickup) or
`online`. **`online` is only recorded for now**: there is no payment gateway yet, nothing is charged.

**Status flow**

| `status` | Show as | Who moves it |
|---|---|---|
| `placed` | Placed · waiting for the shop | the customer, by placing it |
| `accepted` | Accepted · prices and total now set | the shop |
| `out_for_delivery` | On the way (delivery orders) | the shop |
| `ready_for_pickup` | Ready · collect from the shop (pickup orders) | the shop |
| `delivered` | Delivered, or Collected for pickup orders | the shop |
| `cancelled` | Cancelled | the customer (only while `placed`) or the shop (while `placed` or `accepted`; pickup also while `ready_for_pickup`) |

```
Delivery: placed ──(shop accepts + prices)──► accepted ──► out_for_delivery ──► delivered
Pickup:   placed ──(shop accepts + prices)──► accepted ──► ready_for_pickup ──► delivered (collected)
          placed / accepted ──► cancelled          (pickup: also ready_for_pickup ──► cancelled)
```

### 6.1 Create order
`POST /customer/orders`

Each cart line is your `CartEntry`, in snake_case. Its line `id` isn't sent.

| CartEntry (app) | API key | Required | Rule |
|---|---|---|---|
| `itemId` | `item_id` | no | Up to 64 chars. Leave out (or `null` / `""`) for an item the customer typed in. |
| `itemName` | `item_name` | yes | 1–100 chars |
| `categoryId` | `category_id` | yes | 1–50 chars |
| `brand` | `brand` | **no** | Up to 50 chars. Leave it out, send `null` or `""` for no brand. |
| `quantity` | `quantity` | yes | Pack size, 1–30 chars, e.g. `"1kg"`, `"500ml"` |
| `count` | `count` | yes | Packs, 1–99 |
| `isCustom` | `is_custom` | no | Default `false` |

Delivery:
```json
{
  "fulfillment_type": "delivery",
  "address_id": 1,
  "delivery_slot": "evening",
  "items": [
    {"item_id": "rice-basmati", "item_name": "Basmati Rice", "category_id": "rice",
     "brand": "India Gate", "quantity": "5kg", "count": 1},
    {"item_id": "dal-toor", "item_name": "Toor Dal", "category_id": "dal", "quantity": "1kg", "count": 2},
    {"item_name": "Homemade pickle", "category_id": "other", "quantity": "500g", "count": 1, "is_custom": true}
  ],
  "payment_method": "cash_on_delivery",
  "note": "Please ring the bell"
}
```
Pickup (no `address_id`, no `delivery_slot`):
```json
{
  "fulfillment_type": "pickup",
  "items": [{"item_name": "Toor Dal", "category_id": "dal", "quantity": "1kg", "count": 2}],
  "payment_method": "online"
}
```
| Key | Required | Rule |
|---|---|---|
| `fulfillment_type` | no | `"delivery"` (default) or `"pickup"` |
| `address_id` | delivery: **yes**; pickup: **must be left out** | One of the customer's saved addresses (section 5) |
| `delivery_slot` | delivery: no; pickup: **must be left out** | `"asap"` (default), `"afternoon"` or `"evening"` |
| `items` | yes | 1–50 lines |
| `payment_method` | no | `"cash_on_delivery"` (default) or `"online"` (recorded only, nothing is charged yet) |
| `note` | no | For the shop, up to 500 chars |

**201**: `"Order placed successfully."`. `data` is the full order (section 6.3) with `status: "placed"`
and every price `null`:
```json
{
  "status": true,
  "msg": "Order placed successfully.",
  "data": {
    "id": 1,
    "order_number": "ORD-10001",
    "shop_id": 1,
    "shop_name": "FreshMart Grocery",
    "status": "placed",
    "order_date": "2026-12-10T07:29:55.202766Z",
    "item_count": 3,
    "amount": null,
    "payment_method": "cash_on_delivery",
    "fulfillment_type": "delivery",
    "delivery_slot": "evening",
    "delivery_address_type": "home",
    "delivery_address": "House 12, Nissing Road, Karnal, Haryana",
    "note": "Please ring the bell",
    "items": [
      {"id": 1, "item_id": "rice-basmati", "item_name": "Basmati Rice", "category_id": "rice",
       "brand": "India Gate", "quantity": "5kg", "count": 1, "is_custom": false, "price": null, "line_total": null},
      {"id": 2, "item_id": "dal-toor", "item_name": "Toor Dal", "category_id": "dal",
       "brand": null, "quantity": "1kg", "count": 2, "is_custom": false, "price": null, "line_total": null},
      {"id": 3, "item_id": null, "item_name": "Homemade pickle", "category_id": "other",
       "brand": null, "quantity": "500g", "count": 1, "is_custom": true, "price": null, "line_total": null}
    ],
    "items_total": null,
    "delivery_fee": null,
    "updated_at": "2026-12-10T07:29:55.202770Z"
  }
}
```
A pickup order comes back with `"fulfillment_type": "pickup"` and `delivery_slot`,
`delivery_address_type` and `delivery_address` all `null`.

Clear the cart after a 201.

**Errors**

| HTTP | `msg` | When / what to do |
|---|---|---|
| 400 | Choose your trusted shop before placing an order. | No trusted shop → send the user to section 4 |
| 400 | This shop isn't taking orders on Rashloo yet. Please choose another shop. | The trusted shop is `verified: false` |
| 400 | Your trusted shop isn't taking orders right now. Please try again later. | The shop is closed (`open_now: false`) or hidden |
| 400 | Choose a delivery address. (`field: address_id`) | Delivery order without `address_id` |
| 400 | Pickup orders don't take a delivery address or time. (`field: address_id` or `delivery_slot`) | Pickup order sent with one of them |
| 400 | This address is outside the shop's delivery area. (`field: address_id`) | Delivery only: the address is farther than `delivery_radius_km` from the shop. Checked only when the address has coordinates. Suggest pickup. |
| 404 | Address not found. | Wrong `address_id` |
| 400 | `<field> <reason>` | Validation, e.g. `items.0.count Input should be greater than or equal to 1` |

### 6.2 Order history
`GET /customer/orders?status=delivered&limit=20&offset=0`. Newest first.

| Query | Required | Default | Rule |
|---|---|---|---|
| `status` | no | all | One of the statuses above |
| `limit` / `offset` | no | 20 / 0 | `limit` 1–50 |

**200**
```json
{
  "status": true,
  "msg": "Orders fetched successfully.",
  "data": {
    "items": [
      {"id": 1, "order_number": "ORD-10001", "shop_id": 1, "shop_name": "FreshMart Grocery",
       "status": "delivered", "order_date": "2026-12-10T07:29:55.202766Z", "item_count": 4, "amount": 885.0}
    ],
    "total": 1
  }
}
```

### 6.3 Single order detail
`GET /customer/orders/{order_id}`

**200**: an accepted or delivered order has its prices:
```json
{
  "status": true,
  "msg": "Order fetched successfully.",
  "data": {
    "id": 1,
    "order_number": "ORD-10001",
    "shop_id": 1,
    "shop_name": "FreshMart Grocery",
    "status": "delivered",
    "order_date": "2026-12-10T07:29:55.202766Z",
    "item_count": 4,
    "amount": 885.0,
    "payment_method": "cash_on_delivery",
    "fulfillment_type": "delivery",
    "delivery_slot": "asap",
    "delivery_address_type": "home",
    "delivery_address": "House 12, Nissing Road, Karnal, Haryana",
    "note": "Please ring the bell",
    "items": [
      {"id": 1, "item_id": "rice-basmati", "item_name": "Basmati Rice", "category_id": "rice",
       "brand": "India Gate", "quantity": "5kg", "count": 1, "is_custom": false, "price": 420.0, "line_total": 420.0},
      {"id": 2, "item_id": "dal-toor", "item_name": "Toor Dal", "category_id": "dal",
       "brand": null, "quantity": "1kg", "count": 2, "is_custom": false, "price": 110.0, "line_total": 220.0},
      {"id": 3, "item_id": "oil-sunflower", "item_name": "Sunflower Oil", "category_id": "oil",
       "brand": "Fortune", "quantity": "1L", "count": 1, "is_custom": false, "price": 165.0, "line_total": 165.0},
      {"id": 4, "item_id": null, "item_name": "Homemade pickle", "category_id": "other",
       "brand": null, "quantity": "500g", "count": 1, "is_custom": true, "price": 60.0, "line_total": 60.0}
    ],
    "items_total": 865.0,
    "delivery_fee": 20.0,
    "updated_at": "2026-12-10T07:29:55.392737Z"
  }
}
```
**404**: `"Order not found."` (no such order, or not this customer's).

| Field | Meaning |
|---|---|
| `order_number` | Show this to the user, e.g. `ORD-10001` |
| `fulfillment_type` | `delivery` or `pickup`. For pickup show the shop's address instead of a delivery address. |
| `delivery_slot` | `asap` → "As soon as possible", `afternoon`, `evening`. `null` for pickup. |
| `shop_name`, `delivery_address` | As they were when the order was placed; later edits to the shop or address don't change them. `delivery_address` is `null` for pickup. |
| `price` | Price of **one pack**; `line_total` = `price × count`. Both `null` until accepted. |
| `items_total` | Sum of `line_total` |
| `delivery_fee`, `amount` | `amount` = `items_total + delivery_fee`, the total to pay. `null` until accepted. `delivery_fee` is always 0 for pickup. |
| `item_count` | Number of lines in the order |
| `order_date`, `updated_at` | UTC |

**Mapping to the app's `Order` type:** `orderNumber` ← `order_number`, `shopName` ← `shop_name`,
`date` ← `order_date` (format it locally), `status` ← `status` (map to your labels), `amount` ← `amount`,
`itemCount` ← `item_count`, `items[]` ← `items[]` (`name` ← `item_name`, `qty` ← `count`, `price` ←
`price`), `deliveryFee` ← `delivery_fee`, `deliveryAddress` ← `delivery_address`, `paymentMethod` ←
`payment_method` (`"cash_on_delivery"` → "Cash on Delivery", `"online"` → "Online").

### 6.4 Cancel an order
`POST /customer/orders/{order_id}/cancel` (no body). Only while `status` is `placed`. Show the Cancel
button only then.

**200**: `"Order cancelled successfully."`. `data` is the order with `status: "cancelled"`.
**400**: `"This order can no longer be cancelled."` (the shop already accepted it).

### 6.5 Reorder
There is no separate endpoint. Get the old order (6.3), copy each item's `item_id`, `item_name`,
`category_id`, `brand`, `quantity`, `count` and `is_custom` into the cart, let the user review it, then
create a new order (6.1). Pre-select the old `fulfillment_type` and `delivery_slot` if you like.

---

## 7. Delete account

Deletion is permanent and needs an OTP sent to the account's own mobile number.

```
Profile → "Delete account"
  → confirm dialog ("This permanently deletes your account, addresses and trusted shop.")
  → POST /customer/delete-account/send-otp      (SMS goes to the account's number)
  → OTP screen (show sent_to, countdown from resend_in)
  → POST /customer/delete-account {otp}
  → 200: clear tokens and local data, go to the welcome / login screen
```

### 7.1 Send the OTP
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
| 400 | You have orders in progress. You can delete your account once they are delivered or cancelled. | An order is `placed`, `accepted`, `out_for_delivery` or `ready_for_pickup`. Also checked on step 2. |
| 429 | Please wait before requesting another OTP. | Resend tapped before `resend_in` ran out |
| 429 | Too many OTP requests. Please try again after some time. | Hourly OTP limit for this number |
| 503 | We couldn't send the OTP right now. Please try again. | SMS provider failed |

### 7.2 Confirm and delete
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
Past orders stay with the shop for its records, with the customer, delivery address and note removed.

> The delete-account OTP works only here. `/auth/verify-otp` refuses it, so it can't be used to log in.

---

## 8. Store app: the shop and its orders

These calls need a `store` account; a customer account gets **403 "Only store accounts can do this."**
A store's own shop is always `verified: true`, so it can take orders.

### 8.1 Get my shop
`GET /shops/mine`. **200** with the shop. **404** `"You haven't set up your shop yet."` → show the setup form.

### 8.2 Create or update my shop
`PUT /shops/mine`. The first call creates the shop; later calls replace its details (send every field).
```json
{
  "name": "FreshMart Grocery",
  "full_address": "Main Road, Nissing, Karnal",
  "latitude": 29.6875,
  "longitude": 76.9932,
  "phone_number": "9000000001",
  "delivery_radius_km": 5,
  "open_now": true,
  "categories_served": ["atta", "oil", "spices"],
  "is_active": true
}
```
| Key | Required | Rule |
|---|---|---|
| `name` | yes | 2–100 characters |
| `full_address` | yes | 5–500 characters |
| `latitude`, `longitude` | yes | The shop's map pin; customers find the shop by it |
| `phone_number` | no | Shown to customers for "Call my shop". Defaults to the account's mobile. |
| `delivery_radius_km` | no | Default 5; more than 0, up to 25. Orders to addresses farther away are refused. |
| `open_now` | no | Default `true`. The "Open now" switch: `false` refuses new orders. |
| `categories_served` | no | Up to 50 category ids |
| `is_active` | no | Default `true`. `false` hides the shop from search (e.g. closed for holidays). |

**200**: `"Shop saved successfully."` with the shop object (section 4).

### 8.3 Incoming orders
`GET /shops/mine/orders?status=placed&limit=20&offset=0`. Newest first. Same as the customer's history,
plus who ordered:
```json
{
  "status": true,
  "msg": "Orders fetched successfully.",
  "data": {
    "items": [
      {"id": 1, "order_number": "ORD-10001", "shop_id": 1, "shop_name": "FreshMart Grocery",
       "status": "placed", "order_date": "2026-12-10T07:29:55.202766Z", "item_count": 4, "amount": null,
       "customer": {"first_name": "Rohit", "last_name": "Sharma", "mobile_number": "+919876543210"}}
    ],
    "total": 1
  }
}
```
`customer` is `null` when the customer deleted their account.

`GET /shops/mine/orders/{order_id}` is the full order (as in 6.3) plus `customer`.
**404** `"Order not found."` for an order of another shop.

### 8.4 Accept and price an order
`POST /shops/mine/orders/{order_id}/accept`. Only while `placed`. Give a price **per pack** for
**every** item (the item `id`s from the order) and the delivery fee:
```json
{
  "items": [
    {"id": 1, "price": 420},
    {"id": 2, "price": 110},
    {"id": 3, "price": 165},
    {"id": 4, "price": 60}
  ],
  "delivery_fee": 20
}
```
For a **pickup** order leave `delivery_fee` out (or send 0).

**200**: `"Order accepted successfully."`. The order now has `status: "accepted"`, each `price` and
`line_total`, `items_total: 865.0`, `delivery_fee: 20.0` and `amount: 885.0`.

| HTTP | `msg` | When |
|---|---|---|
| 400 | Give a price for every item in the order. (`field: items`) | An item is missing, repeated or isn't in this order |
| 400 | Pickup orders have no delivery fee. (`field: delivery_fee`) | `delivery_fee` above 0 on a pickup order |
| 400 | This order can't move to that status. | The order isn't `placed` any more |
| 400 | `items.0.price Input should be greater than or equal to 0` | Negative price; prices allow 2 decimals |

### 8.5 Move an order on
`POST /shops/mine/orders/{order_id}/status`
```json
{"status": "out_for_delivery"}
```
Check the order's `fulfillment_type` and `delivery_slot` (when to deliver) first.

| From | Delivery order: allowed `status` | Pickup order: allowed `status` |
|---|---|---|
| `placed` | `cancelled` (to take it, use accept) | `cancelled` (to take it, use accept) |
| `accepted` | `out_for_delivery`, `cancelled` | `ready_for_pickup`, `cancelled` |
| `out_for_delivery` | `delivered` | – |
| `ready_for_pickup` | – | `delivered` (collected), `cancelled` (never collected) |

**200**: `"Order status updated successfully."` with the order. **400** `"This order can't move to that
status."` for any other move.

---

## 9. All endpoints in this flow

| Method | Path | Account | Purpose |
|---|---|---|---|
| GET | `/customer/profile` | customer | Whole profile screen |
| PATCH | `/customer/profile` | customer | Edit first / last name |
| GET | `/customer/addresses` | customer | List addresses |
| POST | `/customer/addresses` | customer | Add an address (max 3) |
| PATCH | `/customer/addresses/{id}` | customer | Edit an address / make it the default |
| DELETE | `/customer/addresses/{id}` | customer | Delete an address |
| GET | `/shops/search` | any | All nearby shops, nearest first |
| GET | `/shops/nearest` | any | The single closest shop |
| GET | `/shops/{shop_id}` | any | One shop |
| POST | `/shops` | customer | Add a local shop (unverified) |
| PUT | `/customer/trusted-shop` | customer | Choose / change the trusted shop |
| DELETE | `/customer/trusted-shop` | customer | Remove the trusted shop |
| POST | `/customer/orders` | customer | Create an order from the cart |
| GET | `/customer/orders` | customer | Order history |
| GET | `/customer/orders/{order_id}` | customer | Single order detail |
| POST | `/customer/orders/{order_id}/cancel` | customer | Cancel while `placed` |
| POST | `/customer/delete-account/send-otp` | customer | Delete account, step 1 |
| POST | `/customer/delete-account` | customer | Delete account, step 2 |
| GET | `/shops/mine` | store | The store's own shop |
| PUT | `/shops/mine` | store | Create / update the store's shop |
| GET | `/shops/mine/orders` | store | Incoming orders |
| GET | `/shops/mine/orders/{order_id}` | store | One order, with the customer |
| POST | `/shops/mine/orders/{order_id}/accept` | store | Price every item + delivery fee, accept |
| POST | `/shops/mine/orders/{order_id}/status` | store | `out_for_delivery`, `ready_for_pickup`, `delivered` or `cancelled` |
| POST | `/auth/refresh-token` | – | New tokens when a call returns 403 "Token Expired" |

## 10. Not available yet
- **Real online payment**: `"online"` is stored on the order, but no gateway is connected and nothing is
  charged. There is no payment status yet.
- **Pickup time slots**: only delivery orders take a slot.
- **Notification toggles** (Order updates, Offers and news): no API yet.
- **A verified owner taking over a customer-added shop**: a store account always creates its own shop.
- **Changing the mobile number**: not supported.
