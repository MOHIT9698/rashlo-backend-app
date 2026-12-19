from tests.conftest import signup

API = "/api/v1/shops"
# Karnal, and points at known distances from it.
KARNAL = {"latitude": 29.6857, "longitude": 76.9905}


def _shop(client, mobile, name, lat, lng, **extra):
    headers = signup(client, mobile, user_type="store")
    body = {"name": name, "full_address": f"{name} Road, Karnal", "latitude": lat, "longitude": lng} | extra
    res = client.put(f"{API}/mine", json=body, headers=headers)
    assert res.status_code == 200, res.json()
    return res.json()["data"], headers


def test_store_creates_and_updates_its_shop(client):
    shop, headers = _shop(client, "9000000001", "FreshMart Grocery", 29.6857, 76.9905)
    # The phone defaults to the owner's number.
    assert shop["phone_number"] == "+919000000001"
    assert shop["is_active"] is True

    body = {"name": "FreshMart", "full_address": "Sector 7, Karnal", "latitude": 29.7, "longitude": 77.0}
    res = client.put(f"{API}/mine", json=body | {"phone_number": "9111111111"}, headers=headers)
    assert res.json()["data"]["id"] == shop["id"]
    assert res.json()["data"]["phone_number"] == "+919111111111"
    assert client.get(f"{API}/mine", headers=headers).json()["data"]["name"] == "FreshMart"


def test_store_without_shop(client):
    headers = signup(client, "9000000001", user_type="store")
    res = client.get(f"{API}/mine", headers=headers)
    assert res.status_code == 404
    assert res.json()["msg"] == "You haven't set up your shop yet."


def test_customer_cannot_create_shop(client):
    headers = signup(client, "9876543210")
    body = {"name": "Nope", "full_address": "Somewhere 1", **KARNAL}
    res = client.put(f"{API}/mine", json=body, headers=headers)
    assert res.status_code == 403
    assert res.json()["msg"] == "Only store accounts can do this."


def test_shop_rejects_bad_location(client):
    headers = signup(client, "9000000001", user_type="store")
    body = {"name": "Shop", "full_address": "Somewhere 1", "latitude": 95, "longitude": 76}
    res = client.put(f"{API}/mine", json=body, headers=headers)
    assert res.status_code == 400
    assert res.json()["field"] == "latitude"


def test_search_returns_nearby_active_shops_nearest_first(client):
    _shop(client, "9000000001", "Far Mart", 29.7127, 76.9905)  # ~3 km north
    _shop(client, "9000000002", "Near Mart", 29.6947, 76.9905)  # ~1 km north
    _shop(client, "9000000003", "Delhi Mart", 28.6139, 77.2090)  # ~120 km away
    _shop(client, "9000000004", "Closed Mart", 29.6860, 76.9905, is_active=False)
    customer = signup(client, "9876543210")

    res = client.get(f"{API}/search", params=KARNAL, headers=customer)
    assert res.status_code == 200
    data = res.json()["data"]
    assert [s["name"] for s in data["items"]] == ["Near Mart", "Far Mart"]
    assert data["total"] == 2
    assert 0.9 < data["items"][0]["distance_km"] < 1.1

    # Radius, name filter, paging.
    small = client.get(f"{API}/search", params=KARNAL | {"radius_km": 2}, headers=customer).json()["data"]
    assert [s["name"] for s in small["items"]] == ["Near Mart"]
    named = client.get(f"{API}/search", params=KARNAL | {"q": "far"}, headers=customer).json()["data"]
    assert [s["name"] for s in named["items"]] == ["Far Mart"]
    page = client.get(f"{API}/search", params=KARNAL | {"limit": 1, "offset": 1}, headers=customer).json()
    assert [s["name"] for s in page["data"]["items"]] == ["Far Mart"]
    assert page["data"]["total"] == 2


def test_search_name_filter_treats_wildcards_literally(client):
    _shop(client, "9000000001", "Mart One", 29.6857, 76.9905)
    customer = signup(client, "9876543210")
    data = client.get(f"{API}/search", params=KARNAL | {"q": "%"}, headers=customer).json()["data"]
    assert data["total"] == 0


def test_search_validation_and_auth(client):
    customer = signup(client, "9876543210")
    assert client.get(f"{API}/search", params=KARNAL).status_code == 401
    res = client.get(f"{API}/search", params={"latitude": 29.6}, headers=customer)
    assert res.status_code == 400
    assert res.json()["field"] == "longitude"
    res = client.get(f"{API}/search", params=KARNAL | {"radius_km": 100}, headers=customer)
    assert res.status_code == 400
    assert res.json()["field"] == "radius_km"


def test_get_shop(client):
    shop, _ = _shop(client, "9000000001", "FreshMart", 29.6857, 76.9905)
    customer = signup(client, "9876543210")
    assert client.get(f"{API}/{shop['id']}", headers=customer).json()["data"]["name"] == "FreshMart"
    assert client.get(f"{API}/9999", headers=customer).status_code == 404


# ---- Customer adds a local shop ----


def _local(name="Sharma Kirana", lat=29.6900, lng=76.9900, **extra):
    return {"name": name, "full_address": "Old Bazaar, Karnal", "latitude": lat, "longitude": lng} | extra


def test_customer_adds_unverified_shop_and_can_trust_it(client):
    customer = signup(client, "9876543210")
    res = client.post(API, json=_local(categories_served=["atta", "oil"]), headers=customer)
    assert res.status_code == 201
    shop = res.json()["data"]
    assert shop["verified"] is False
    assert shop["phone_number"] is None
    assert shop["categories_served"] == ["atta", "oil"]

    # It shows up in search, marked unverified, and can be chosen as trusted shop.
    found = client.get(f"{API}/search", params=KARNAL, headers=customer).json()["data"]["items"]
    assert [(s["name"], s["verified"]) for s in found] == [("Sharma Kirana", False)]
    res = client.put("/api/v1/customer/trusted-shop", json={"shop_id": shop["id"]}, headers=customer)
    assert res.status_code == 200


def test_store_shop_is_verified_with_delivery_details(client):
    shop, _ = _shop(
        client,
        "9000000001",
        "FreshMart",
        29.6857,
        76.9905,
        delivery_radius_km=3,
        open_now=False,
        categories_served=["atta"],
    )
    assert shop["verified"] is True
    assert (shop["delivery_radius_km"], shop["open_now"], shop["categories_served"]) == (3, False, ["atta"])


def test_same_shop_cannot_be_added_twice(client):
    customer = signup(client, "9876543210")
    assert client.post(API, json=_local(), headers=customer).status_code == 201
    # Same name (any case) within 100 m.
    res = client.post(API, json=_local(name="sharma kirana", lat=29.6903), headers=customer)
    assert res.status_code == 409
    assert res.json()["msg"] == "This shop is already listed. Search for it instead."
    # Same name far away is another shop.
    assert client.post(API, json=_local(lat=29.75), headers=customer).status_code == 201


def test_customer_add_limit(client):
    customer = signup(client, "9876543210")
    for i in range(5):
        assert (
            client.post(API, json=_local(name=f"Shop {i}", lat=29.6 + i / 100), headers=customer).status_code
            == 201
        )
    res = client.post(API, json=_local(name="One more"), headers=customer)
    assert res.status_code == 400
    assert res.json()["msg"] == "You can add up to 5 shops."


def test_store_account_cannot_add_local_shop(client):
    headers = signup(client, "9000000001", user_type="store")
    assert client.post(API, json=_local(), headers=headers).status_code == 403


# ---- Nearest shop, delivers_here, verified_only ----


def test_search_marks_shops_that_deliver_here(client):
    _shop(client, "9000000001", "Near Mart", 29.6947, 76.9905, delivery_radius_km=2)  # ~1 km
    _shop(client, "9000000002", "Far Mart", 29.7127, 76.9905, delivery_radius_km=2)  # ~3 km
    customer = signup(client, "9876543210")
    items = client.get(f"{API}/search", params=KARNAL, headers=customer).json()["data"]["items"]
    assert [(s["name"], s["delivers_here"]) for s in items] == [("Near Mart", True), ("Far Mart", False)]


def test_nearest_shop(client):
    customer = signup(client, "9876543210")
    res = client.get(f"{API}/nearest", params=KARNAL, headers=customer)
    assert res.status_code == 404 and res.json()["msg"] == "No shop found near you."

    _shop(client, "9000000001", "Far Mart", 29.7127, 76.9905)  # ~3 km
    _shop(client, "9000000002", "Delhi Mart", 28.6139, 77.2090)  # ~120 km
    client.post(API, json=_local("Sharma Kirana", 29.6860, 76.9905), headers=customer)  # ~30 m, unverified

    nearest = client.get(f"{API}/nearest", params=KARNAL, headers=customer).json()["data"]
    assert (nearest["name"], nearest["verified"], nearest["delivers_here"]) == ("Sharma Kirana", False, True)
    params = KARNAL | {"verified_only": True}
    assert client.get(f"{API}/nearest", params=params, headers=customer).json()["data"]["name"] == "Far Mart"
    found = client.get(f"{API}/search", params=params, headers=customer).json()["data"]["items"]
    assert [s["name"] for s in found] == ["Far Mart"]
    assert client.get(f"{API}/nearest", params={"latitude": 29.6}, headers=customer).status_code == 400
