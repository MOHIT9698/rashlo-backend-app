from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select, update

from auth.models import OtpRequest, User
from customers.models import Address, TrustedShop
from orders.models import Order
from shops.models import Shop
from tests.conftest import MOCK_OTP, signup

API = "/api/v1/customer"
MOBILE = "9876543210"
HOME = {"address_type": "home", "full_address": "House 12, Nissing Road, Karnal, Haryana"}


def _store_shop(client, mobile="9000000001", name="FreshMart Grocery", **extra):
    headers = signup(client, mobile, user_type="store")
    body = {"name": name, "full_address": "Model Town, Karnal", "latitude": 29.69, "longitude": 76.99}
    res = client.put("/api/v1/shops/mine", json=body | extra, headers=headers)
    return res.json()["data"]


# ---- Profile ----


def test_profile_of_new_customer(client):
    headers = signup(client, MOBILE)
    res = client.get(f"{API}/profile", headers=headers)
    assert res.status_code == 200
    data = res.json()["data"]
    assert data == {
        "id": data["id"],
        "first_name": "Rohit",
        "last_name": "Sharma",
        "mobile_number": "+919876543210",
        "trusted_shop": None,
        "my_orders_count": 0,
        "last_order": None,
        "addresses": [],
    }


def test_profile_shows_trusted_shop_orders_and_addresses(client, db):
    headers = signup(client, MOBILE)
    shop = _store_shop(client)
    other = _store_shop(client, mobile="9000000002", name="Corner Store")
    client.put(f"{API}/trusted-shop", json={"shop_id": shop["id"]}, headers=headers)
    client.post(f"{API}/addresses", json=HOME, headers=headers)

    customer_id = db.scalar(select(User.id).where(User.mobile_number == "+919876543210"))
    now = datetime.now(UTC)
    db.add_all(
        [
            Order(
                customer_id=customer_id,
                shop_id=shop["id"],
                shop_name="FreshMart Grocery",
                delivery_slot="asap",
                created_at=now - timedelta(days=3),
            ),
            Order(
                customer_id=customer_id,
                shop_id=other["id"],
                shop_name="Corner Store",
                fulfillment_type="pickup",
                created_at=now - timedelta(days=1),
            ),
        ]
    )
    db.commit()

    data = client.get(f"{API}/profile", headers=headers).json()["data"]
    assert data["trusted_shop"]["name"] == "FreshMart Grocery"
    assert data["trusted_shop"]["phone_number"] == "+919000000001"
    assert data["my_orders_count"] == 2
    assert data["last_order"]["trusted_shop"] == {"id": other["id"], "name": "Corner Store"}
    assert data["last_order"]["order_date"].startswith((now - timedelta(days=1)).date().isoformat())
    assert [a["address_type"] for a in data["addresses"]] == ["home"]


def test_update_profile(client):
    headers = signup(client, MOBILE)
    res = client.patch(f"{API}/profile", json={"first_name": "  Rohit  Kumar "}, headers=headers)
    assert res.status_code == 200
    assert res.json()["data"]["first_name"] == "Rohit Kumar"
    assert res.json()["data"]["last_name"] == "Sharma"

    assert client.patch(f"{API}/profile", json={"last_name": None}, headers=headers).status_code == 400
    assert client.patch(f"{API}/profile", json={"last_name": "R2D2"}, headers=headers).status_code == 400


def test_store_account_cannot_use_customer_routes(client):
    headers = signup(client, "9000000001", user_type="store")
    res = client.get(f"{API}/profile", headers=headers)
    assert res.status_code == 403
    assert res.json()["msg"] == "Only customer accounts can do this."


def test_customer_routes_need_a_token(client):
    assert client.get(f"{API}/profile").status_code == 401


# ---- Addresses ----


def test_first_address_is_default_and_limit_is_three(client):
    headers = signup(client, MOBILE)
    first = client.post(f"{API}/addresses", json=HOME, headers=headers)
    assert first.status_code == 201
    assert first.json()["data"]["is_default"] is True

    work = HOME | {"address_type": "work", "full_address": "Sector 12 Office, Karnal"}
    assert client.post(f"{API}/addresses", json=work, headers=headers).json()["data"]["is_default"] is False
    other = HOME | {"address_type": "other", "latitude": 29.69, "longitude": 76.99}
    assert client.post(f"{API}/addresses", json=other, headers=headers).status_code == 201

    res = client.post(f"{API}/addresses", json=HOME, headers=headers)
    assert res.status_code == 400
    assert res.json()["msg"] == "You can save up to 3 addresses. Delete one to add another."

    listed = client.get(f"{API}/addresses", headers=headers).json()["data"]
    assert [a["address_type"] for a in listed] == ["home", "work", "other"]


def test_new_default_address_replaces_old_default(client, db):
    headers = signup(client, MOBILE)
    home = client.post(f"{API}/addresses", json=HOME, headers=headers).json()["data"]
    work = client.post(
        f"{API}/addresses", json=HOME | {"address_type": "work", "is_default": True}, headers=headers
    ).json()["data"]
    assert db.scalar(select(func.count()).select_from(Address).where(Address.is_default.is_(True))) == 1
    listed = client.get(f"{API}/addresses", headers=headers).json()["data"]
    assert [a["id"] for a in listed] == [work["id"], home["id"]]

    # Making the old one default again through update.
    res = client.patch(f"{API}/addresses/{home['id']}", json={"is_default": True}, headers=headers)
    assert res.json()["data"]["is_default"] is True
    assert client.get(f"{API}/addresses", headers=headers).json()["data"][0]["id"] == home["id"]


def test_update_address(client):
    headers = signup(client, MOBILE)
    home = client.post(f"{API}/addresses", json=HOME, headers=headers).json()["data"]
    res = client.patch(
        f"{API}/addresses/{home['id']}",
        json={"address_type": "other", "full_address": "Flat 4, Sector 6, Karnal"},
        headers=headers,
    )
    assert res.status_code == 200
    assert res.json()["data"]["address_type"] == "other"
    assert res.json()["data"]["full_address"] == "Flat 4, Sector 6, Karnal"

    # The only default can't be switched off directly.
    res = client.patch(f"{API}/addresses/{home['id']}", json={"is_default": False}, headers=headers)
    assert res.status_code == 400
    assert res.json()["msg"] == "Set another address as default instead."


def test_address_validation(client):
    headers = signup(client, MOBILE)
    assert (
        client.post(f"{API}/addresses", json=HOME | {"address_type": "office"}, headers=headers).status_code
        == 400
    )
    assert (
        client.post(f"{API}/addresses", json=HOME | {"full_address": "ab"}, headers=headers).status_code
        == 400
    )
    # A location needs both coordinates.
    assert client.post(f"{API}/addresses", json=HOME | {"latitude": 29.6}, headers=headers).status_code == 400
    home = client.post(f"{API}/addresses", json=HOME, headers=headers).json()["data"]
    res = client.patch(f"{API}/addresses/{home['id']}", json={"full_address": None}, headers=headers)
    assert res.status_code == 400


def test_delete_default_address_promotes_the_oldest(client):
    headers = signup(client, MOBILE)
    home = client.post(f"{API}/addresses", json=HOME, headers=headers).json()["data"]
    work = client.post(f"{API}/addresses", json=HOME | {"address_type": "work"}, headers=headers).json()[
        "data"
    ]
    res = client.delete(f"{API}/addresses/{home['id']}", headers=headers)
    assert res.status_code == 200
    assert res.json() == {"status": True, "msg": "Address deleted successfully."}
    listed = client.get(f"{API}/addresses", headers=headers).json()["data"]
    assert [(a["id"], a["is_default"]) for a in listed] == [(work["id"], True)]


def test_cannot_touch_another_customers_address(client):
    mine = signup(client, MOBILE)
    theirs = signup(client, "9123456789")
    address = client.post(f"{API}/addresses", json=HOME, headers=theirs).json()["data"]
    assert client.patch(f"{API}/addresses/{address['id']}", json=HOME, headers=mine).status_code == 404
    assert client.delete(f"{API}/addresses/{address['id']}", headers=mine).status_code == 404


# ---- Trusted shop ----


def test_choose_change_and_remove_trusted_shop(client):
    headers = signup(client, MOBILE)
    first = _store_shop(client)
    second = _store_shop(client, mobile="9000000002", name="Corner Store")

    res = client.put(f"{API}/trusted-shop", json={"shop_id": first["id"]}, headers=headers)
    assert res.status_code == 200
    assert res.json()["data"]["name"] == "FreshMart Grocery"

    client.put(f"{API}/trusted-shop", json={"shop_id": second["id"]}, headers=headers)
    assert client.get(f"{API}/profile", headers=headers).json()["data"]["trusted_shop"]["id"] == second["id"]

    assert client.delete(f"{API}/trusted-shop", headers=headers).status_code == 200
    assert client.get(f"{API}/profile", headers=headers).json()["data"]["trusted_shop"] is None


def test_cannot_trust_missing_or_inactive_shop(client):
    headers = signup(client, MOBILE)
    closed = _store_shop(client, is_active=False)
    assert client.put(f"{API}/trusted-shop", json={"shop_id": 999}, headers=headers).status_code == 404
    res = client.put(f"{API}/trusted-shop", json={"shop_id": closed["id"]}, headers=headers)
    assert res.status_code == 404
    assert res.json()["msg"] == "Shop not found."


# ---- Delete account ----


def test_delete_account_needs_otp_then_removes_everything(client, db):
    headers = signup(client, MOBILE)
    shop = _store_shop(client)
    client.put(f"{API}/trusted-shop", json={"shop_id": shop["id"]}, headers=headers)
    client.post(f"{API}/addresses", json=HOME, headers=headers)
    customer_id = db.scalar(select(User.id).where(User.mobile_number == "+919876543210"))
    db.add(
        Order(
            customer_id=customer_id,
            shop_id=shop["id"],
            shop_name="FreshMart Grocery",
            status="delivered",
            delivery_slot="evening",
            delivery_address="House 12, Nissing Road, Karnal, Haryana",
            note="Ring twice",
        )
    )
    db.commit()

    # Without requesting an OTP first.
    res = client.post(f"{API}/delete-account", json={"otp": MOCK_OTP}, headers=headers)
    assert res.status_code == 400
    assert res.json()["msg"] == "Please request an OTP first."

    sent = client.post(f"{API}/delete-account/send-otp", headers=headers)
    assert sent.status_code == 200
    assert sent.json()["data"]["purpose"] == "delete_account"
    assert client.post(f"{API}/delete-account", json={"otp": "000000"}, headers=headers).status_code == 401

    res = client.post(f"{API}/delete-account", json={"otp": MOCK_OTP}, headers=headers)
    assert res.status_code == 200
    assert res.json()["msg"] == "Your account has been deleted permanently."

    db.expire_all()
    assert db.get(User, customer_id) is None
    assert db.scalar(select(func.count()).select_from(Address)) == 0
    assert db.scalar(select(func.count()).select_from(TrustedShop)) == 0
    assert db.scalar(select(OtpRequest).where(OtpRequest.mobile_number == "+919876543210")) is None
    # The shop keeps the order, without the customer.
    order = db.scalar(select(Order))
    assert order.customer_id is None and order.shop_id == shop["id"]
    # Nothing on it points to the person any more.
    assert order.delivery_address is None and order.note is None
    assert db.get(Shop, shop["id"]) is not None

    # The old token is dead, and the number can register again.
    assert client.get(f"{API}/profile", headers=headers).status_code == 403
    signup(client, MOBILE)


def test_delete_account_otp_cannot_log_in(client, db):
    headers = signup(client, MOBILE)
    db.execute(update(OtpRequest).values(created_at=datetime.now(UTC) - timedelta(minutes=2)))
    db.commit()
    assert client.post(f"{API}/delete-account/send-otp", headers=headers).status_code == 200
    body = {"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "delete_account"}
    res = client.post("/api/v1/auth/verify-otp", json=body)
    assert res.status_code == 400
    assert res.json() == {"msg": "purpose must be register or login", "status": False, "field": "purpose"}
    assert client.post("/api/v1/auth/resend-otp", json=body).status_code == 400


def test_store_account_cannot_delete_through_customer_route(client):
    headers = signup(client, "9000000001", user_type="store")
    assert client.post(f"{API}/delete-account/send-otp", headers=headers).status_code == 403
