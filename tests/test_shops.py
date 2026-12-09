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
