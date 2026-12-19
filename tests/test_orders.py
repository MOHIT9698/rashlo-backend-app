from sqlalchemy import update

from shops.models import Shop
from tests.conftest import signup

ORDERS = "/api/v1/customer/orders"
STORE = "/api/v1/shops/mine/orders"
CART = [
    {
        "item_id": "rice-basmati",
        "item_name": "Basmati Rice",
        "category_id": "rice",
        "brand": "India Gate",
        "quantity": "5kg",
        "count": 1,
    },
    {"item_id": "dal-toor", "item_name": "Toor Dal", "category_id": "dal", "quantity": "1kg", "count": 2},
    {
        "item_name": "Homemade pickle",
        "category_id": "other",
        "quantity": "500g",
        "count": 1,
        "is_custom": True,
    },
]


def _setup(client, shop_extra=None, address_extra=None):
    """A store with a verified shop, and a customer who trusts it and has a home address."""
    store = signup(client, "9000000001", user_type="store")
    body = {
        "name": "FreshMart Grocery",
        "full_address": "Main Road, Nissing, Karnal",
        "latitude": 29.6875,
        "longitude": 76.9932,
        "delivery_radius_km": 5,
    } | (shop_extra or {})
    shop = client.put("/api/v1/shops/mine", json=body, headers=store).json()["data"]
    customer = signup(client, "9876543210")
    client.put("/api/v1/customer/trusted-shop", json={"shop_id": shop["id"]}, headers=customer)
    address = {
        "address_type": "home",
        "full_address": "House 12, Nissing Road, Karnal, Haryana",
        "latitude": 29.6857,
        "longitude": 76.9905,
    } | (address_extra or {})
    address = client.post("/api/v1/customer/addresses", json=address, headers=customer).json()["data"]
    return store, customer, shop, address


def _place(client, customer, address, **extra):
    return client.post(ORDERS, json={"address_id": address["id"], "items": CART} | extra, headers=customer)


def test_place_order_and_read_it_back(client):
    _, customer, shop, address = _setup(client)
    res = _place(client, customer, address, note="Ring the bell")
    assert res.status_code == 201
    order = res.json()["data"]
    assert order["order_number"] == f"ORD-{10000 + order['id']}"
    assert order["status"] == "placed"
    assert (order["shop_id"], order["shop_name"]) == (shop["id"], "FreshMart Grocery")
    assert order["delivery_address"] == "House 12, Nissing Road, Karnal, Haryana"
    assert order["delivery_address_type"] == "home"
    assert order["payment_method"] == "cash_on_delivery"
    assert order["item_count"] == 3
    # No prices until the shop accepts.
    assert order["amount"] is None and order["delivery_fee"] is None
    assert [(i["item_name"], i["brand"], i["count"], i["price"]) for i in order["items"]] == [
        ("Basmati Rice", "India Gate", 1, None),
        ("Toor Dal", None, 2, None),
        ("Homemade pickle", None, 1, None),
    ]
    assert order["items"][2]["is_custom"] is True and order["items"][2]["item_id"] is None

    assert client.get(f"{ORDERS}/{order['id']}", headers=customer).json()["data"] == order
    history = client.get(ORDERS, headers=customer).json()["data"]
    assert history["total"] == 1
    assert history["items"][0]["order_number"] == order["order_number"]

    profile = client.get("/api/v1/customer/profile", headers=customer).json()["data"]
    assert profile["my_orders_count"] == 1
    assert profile["last_order"]["trusted_shop"] == {"id": shop["id"], "name": "FreshMart Grocery"}


def test_full_lifecycle_with_store(client):
    store, customer, _, address = _setup(client)
    order = _place(client, customer, address).json()["data"]

    listed = client.get(STORE, headers=store).json()["data"]
    assert listed["total"] == 1
    assert listed["items"][0]["customer"] == {
        "first_name": "Rohit",
        "last_name": "Sharma",
        "mobile_number": "+919876543210",
    }

    ids = [i["id"] for i in order["items"]]
    body = {
        "items": [{"id": ids[0], "price": 420}, {"id": ids[1], "price": 110.5}, {"id": ids[2], "price": 80}],
        "delivery_fee": 20,
    }
    res = client.post(f"{STORE}/{order['id']}/accept", json=body, headers=store)
    assert res.status_code == 200
    accepted = res.json()["data"]
    assert accepted["status"] == "accepted"
    assert [i["line_total"] for i in accepted["items"]] == [420.0, 221.0, 80.0]
    assert (accepted["items_total"], accepted["delivery_fee"], accepted["amount"]) == (721.0, 20.0, 741.0)

    # The customer can't cancel once accepted.
    res = client.post(f"{ORDERS}/{order['id']}/cancel", headers=customer)
    assert res.status_code == 400
    assert res.json()["msg"] == "This order can no longer be cancelled."

    # Skipping a step is refused; the right order works.
    assert (
        client.post(f"{STORE}/{order['id']}/status", json={"status": "delivered"}, headers=store).status_code
        == 400
    )
    for status in ("out_for_delivery", "delivered"):
        res = client.post(f"{STORE}/{order['id']}/status", json={"status": status}, headers=store)
        assert res.status_code == 200 and res.json()["data"]["status"] == status

    mine = client.get(f"{ORDERS}/{order['id']}", headers=customer).json()["data"]
    assert (mine["status"], mine["amount"]) == ("delivered", 741.0)
    assert client.get(ORDERS, params={"status": "delivered"}, headers=customer).json()["data"]["total"] == 1
    assert client.get(ORDERS, params={"status": "placed"}, headers=customer).json()["data"]["total"] == 0


def test_accept_needs_a_price_for_every_item(client):
    store, customer, _, address = _setup(client)
    order = _place(client, customer, address).json()["data"]
    body = {"items": [{"id": order["items"][0]["id"], "price": 420}], "delivery_fee": 0}
    res = client.post(f"{STORE}/{order['id']}/accept", json=body, headers=store)
    assert res.status_code == 400
    assert res.json()["msg"] == "Give a price for every item in the order."
    res = client.post(
        f"{STORE}/{order['id']}/accept", json={"items": [{"id": 1, "price": -5}]}, headers=store
    )
    assert res.status_code == 400


def test_customer_cancels_placed_order(client):
    store, customer, _, address = _setup(client)
    order = _place(client, customer, address).json()["data"]
    res = client.post(f"{ORDERS}/{order['id']}/cancel", headers=customer)
    assert res.status_code == 200 and res.json()["data"]["status"] == "cancelled"
    # A cancelled order can't be accepted.
    body = {"items": [{"id": i["id"], "price": 1} for i in order["items"]]}
    assert client.post(f"{STORE}/{order['id']}/accept", json=body, headers=store).status_code == 400


def test_order_needs_a_trusted_shop(client):
    customer = signup(client, "9876543210")
    address = client.post(
        "/api/v1/customer/addresses",
        json={"address_type": "home", "full_address": "House 12, Karnal"},
        headers=customer,
    ).json()["data"]
    res = _place(client, customer, address)
    assert res.status_code == 400
    assert res.json()["msg"] == "Choose your trusted shop before placing an order."


def test_unverified_shop_takes_no_orders(client):
    customer = signup(client, "9876543210")
    local = {
        "name": "Sharma Kirana",
        "full_address": "Old Bazaar, Karnal",
        "latitude": 29.69,
        "longitude": 76.99,
    }
    shop = client.post("/api/v1/shops", json=local, headers=customer).json()["data"]
    client.put("/api/v1/customer/trusted-shop", json={"shop_id": shop["id"]}, headers=customer)
    address = client.post(
        "/api/v1/customer/addresses",
        json={"address_type": "home", "full_address": "House 12, Karnal"},
        headers=customer,
    ).json()["data"]
    res = _place(client, customer, address)
    assert res.status_code == 400
    assert res.json()["msg"] == "This shop isn't taking orders on Rashloo yet. Please choose another shop."


def test_closed_shop_takes_no_orders(client):
    _, customer, _, address = _setup(client, shop_extra={"open_now": False})
    res = _place(client, customer, address)
    assert res.status_code == 400
    assert res.json()["msg"] == "Your trusted shop isn't taking orders right now. Please try again later."


def test_address_outside_delivery_area(client):
    _, customer, _, address = _setup(client, address_extra={"latitude": 29.80, "longitude": 76.99})
    res = _place(client, customer, address)
    assert res.status_code == 400
    assert res.json() == {
        "msg": "This address is outside the shop's delivery area.",
        "status": False,
        "field": "address_id",
    }


def test_order_validation(client):
    _, customer, _, address = _setup(client)
    assert (
        client.post(ORDERS, json={"address_id": address["id"], "items": []}, headers=customer).status_code
        == 400
    )
    bad = [CART[0] | {"count": 0}]
    res = client.post(ORDERS, json={"address_id": address["id"], "items": bad}, headers=customer)
    assert res.status_code == 400 and res.json()["field"] == "items.0.count"
    assert client.post(ORDERS, json={"address_id": 999, "items": CART}, headers=customer).status_code == 404


def test_orders_are_private(client, db):
    store, customer, _, address = _setup(client)
    order = _place(client, customer, address).json()["data"]
    other = signup(client, "9123456789")
    assert client.get(f"{ORDERS}/{order['id']}", headers=other).status_code == 404
    assert client.post(f"{ORDERS}/{order['id']}/cancel", headers=other).status_code == 404
    assert client.get(ORDERS, headers=other).json()["data"]["total"] == 0
    # Another store can't see or touch it.
    rival = signup(client, "9000000002", user_type="store")
    client.put(
        "/api/v1/shops/mine",
        json={"name": "Rival", "full_address": "Sector 7, Karnal", "latitude": 29.7, "longitude": 77.0},
        headers=rival,
    )
    assert client.get(f"{STORE}/{order['id']}", headers=rival).status_code == 404
    assert client.get(f"{STORE}/{order['id']}", headers=store).status_code == 200


def test_order_keeps_shop_name_and_address_after_changes(client, db):
    store, customer, shop, address = _setup(client)
    order = _place(client, customer, address).json()["data"]
    client.put(
        "/api/v1/shops/mine",
        json={
            "name": "FreshMart Renamed",
            "full_address": "Main Road, Karnal",
            "latitude": 29.6875,
            "longitude": 76.9932,
        },
        headers=store,
    )
    client.patch(
        f"/api/v1/customer/addresses/{address['id']}",
        json={"full_address": "New place, Karnal"},
        headers=customer,
    )
    again = client.get(f"{ORDERS}/{order['id']}", headers=customer).json()["data"]
    assert again["shop_name"] == "FreshMart Grocery"
    assert again["delivery_address"] == "House 12, Nissing Road, Karnal, Haryana"


def test_cannot_delete_account_with_order_in_progress(client, db):
    _, customer, _, address = _setup(client)
    _place(client, customer, address)
    res = client.post("/api/v1/customer/delete-account/send-otp", headers=customer)
    assert res.status_code == 400
    assert res.json()["msg"].startswith("You have orders in progress.")


def test_inactive_trusted_shop_takes_no_orders(client, db):
    _, customer, shop, address = _setup(client)
    db.execute(update(Shop).where(Shop.id == shop["id"]).values(is_active=False))
    db.commit()
    assert _place(client, customer, address).status_code == 400


# ---- Delivery slot, pickup, online payment, optional brand ----


def test_delivery_defaults_to_asap_and_takes_a_slot(client):
    _, customer, _, address = _setup(client)
    order = _place(client, customer, address).json()["data"]
    assert (order["fulfillment_type"], order["delivery_slot"]) == ("delivery", "asap")
    order = _place(client, customer, address, delivery_slot="evening").json()["data"]
    assert order["delivery_slot"] == "evening"
    res = _place(client, customer, address, delivery_slot="midnight")
    assert res.status_code == 400 and res.json()["field"] == "delivery_slot"


def test_delivery_needs_an_address(client):
    _, customer, _, _ = _setup(client)
    res = client.post(ORDERS, json={"items": CART}, headers=customer)
    assert res.status_code == 400
    assert (res.json()["field"], res.json()["msg"]) == ("address_id", "Choose a delivery address.")


def test_pickup_order_lifecycle(client):
    store, customer, _, address = _setup(client, address_extra={"latitude": 28.6139, "longitude": 77.2090})
    pickup = {"fulfillment_type": "pickup", "items": CART, "payment_method": "online"}
    res = client.post(ORDERS, json=pickup, headers=customer)
    assert res.status_code == 201, res.json()
    order = res.json()["data"]
    # No address or slot, and the delivery radius doesn't matter.
    assert order["fulfillment_type"] == "pickup" and order["payment_method"] == "online"
    assert order["delivery_slot"] is None and order["delivery_address"] is None

    # An address or slot on a pickup order is a mistake.
    for extra in ({"address_id": address["id"]}, {"delivery_slot": "asap"}):
        res = client.post(ORDERS, json=pickup | extra, headers=customer)
        assert res.status_code == 400 and res.json()["field"] == next(iter(extra))

    ids = [item["id"] for item in order["items"]]
    prices = [{"id": i, "price": 10} for i in ids]
    res = client.post(
        f"{STORE}/{order['id']}/accept", json={"items": prices, "delivery_fee": 20}, headers=store
    )
    assert res.status_code == 400 and res.json()["field"] == "delivery_fee"
    res = client.post(f"{STORE}/{order['id']}/accept", json={"items": prices}, headers=store)
    assert res.json()["data"]["delivery_fee"] == 0.0

    move = lambda s: client.post(f"{STORE}/{order['id']}/status", json={"status": s}, headers=store)  # noqa: E731
    assert move("out_for_delivery").status_code == 400
    assert move("ready_for_pickup").json()["data"]["status"] == "ready_for_pickup"
    assert move("delivered").json()["data"]["status"] == "delivered"


def test_delivery_order_cannot_be_ready_for_pickup(client):
    store, customer, _, address = _setup(client)
    order = _place(client, customer, address).json()["data"]
    prices = [{"id": item["id"], "price": 10} for item in order["items"]]
    client.post(f"{STORE}/{order['id']}/accept", json={"items": prices}, headers=store)
    res = client.post(f"{STORE}/{order['id']}/status", json={"status": "ready_for_pickup"}, headers=store)
    assert res.status_code == 400


def test_pickup_waiting_blocks_account_deletion(client, db):
    store, customer, _, _ = _setup(client)
    order = client.post(ORDERS, json={"fulfillment_type": "pickup", "items": CART}, headers=customer).json()[
        "data"
    ]
    prices = [{"id": item["id"], "price": 10} for item in order["items"]]
    client.post(f"{STORE}/{order['id']}/accept", json={"items": prices}, headers=store)
    client.post(f"{STORE}/{order['id']}/status", json={"status": "ready_for_pickup"}, headers=store)
    res = client.post("/api/v1/customer/delete-account/send-otp", headers=customer)
    assert res.status_code == 400


def test_brand_is_optional(client):
    _, customer, _, address = _setup(client)
    lines = [
        {"item_name": "Salt", "category_id": "salt", "quantity": "1kg", "count": 1},
        {"item_name": "Sugar", "category_id": "sugar", "quantity": "1kg", "count": 1, "brand": None},
        {
            "item_name": "Atta",
            "category_id": "atta",
            "quantity": "5kg",
            "count": 1,
            "brand": "  ",
            "item_id": "",
        },
    ]
    res = client.post(ORDERS, json={"address_id": address["id"], "items": lines}, headers=customer)
    assert res.status_code == 201, res.json()
    assert [(i["brand"], i["item_id"]) for i in res.json()["data"]["items"]] == [(None, None)] * 3
