from datetime import UTC, datetime, timedelta

from sqlalchemy import select, update

from auth.models import OtpRequest, User
from config import get_settings
from tests.conftest import MOCK_OTP

API = "/api/v1/auth"
MOBILE = "9876543210"
E164 = "+919876543210"
DETAILS = {"first_name": "Aman", "last_name": "Verma", "mobile_number": MOBILE, "user_type": "customer"}


def _allow_resend(db):
    """Move every OTP back in time so the resend cooldown is over."""
    db.execute(update(OtpRequest).values(created_at=datetime.now(UTC) - timedelta(minutes=2)))
    db.commit()


def _register(client, **overrides):
    assert client.post(f"{API}/register", json=DETAILS | overrides).status_code == 200
    return client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "register"}
    )


# ---- Register ----


def test_register_sends_otp_and_does_not_create_user_yet(client, db):
    res = client.post(f"{API}/register", json=DETAILS)
    assert res.status_code == 200
    body = res.json()
    assert body["msg"] == "OTP sent successfully."
    assert body["data"] == {
        "sent_to": "+91******3210",
        "purpose": "register",
        "expires_in": 300,
        "resend_in": 30,
    }
    assert db.scalar(select(User)) is None
    # Only a hash of the code is stored.
    assert MOCK_OTP not in db.scalar(select(OtpRequest)).code_hash


def test_register_verify_creates_user_and_returns_tokens(client, db):
    res = _register(client)
    assert res.status_code == 201
    body = res.json()
    assert body["msg"] == "Registered successfully."
    assert body["data"]["user"]["mobile_number"] == E164
    assert body["data"]["user"]["user_type"] == "customer"
    assert body["data"]["access_token"] and body["data"]["refresh_token"]
    # The access token lasts 15 days.
    assert body["data"]["expires_in"] == 15 * 24 * 60 * 60
    assert db.scalar(select(User)).first_name == "Aman"


def test_register_as_store(client):
    assert _register(client, user_type="store").json()["data"]["user"]["user_type"] == "store"


def test_register_existing_mobile_is_refused(client):
    _register(client)
    res = client.post(f"{API}/register", json=DETAILS | {"mobile_number": "+91 98765-43210"})
    assert res.status_code == 409
    assert res.json() == {
        "msg": "This mobile number is already registered. Please log in.",
        "status": False,
        "field": "mobile_number",
    }


def test_register_rejects_bad_user_type(client):
    res = client.post(f"{API}/register", json=DETAILS | {"user_type": "admin"})
    assert res.status_code == 400
    assert res.json()["field"] == "user_type"


def test_register_rejects_bad_mobile(client):
    for bad in ["12345", "5876543210", "abcdefghij"]:
        res = client.post(f"{API}/register", json=DETAILS | {"mobile_number": bad})
        assert res.status_code == 400, bad
        assert res.json()["field"] == "mobile_number"
        # The submitted value is never echoed back.
        assert bad not in res.json()["msg"]


def test_register_rejects_missing_or_bad_name(client):
    assert client.post(f"{API}/register", json=DETAILS | {"first_name": ""}).status_code == 400
    assert client.post(f"{API}/register", json=DETAILS | {"last_name": "R2D2"}).status_code == 400


# ---- Login ----


def test_login_flow(client, db):
    _register(client)
    _allow_resend(db)
    res = client.post(f"{API}/login", json={"mobile_number": MOBILE})
    assert res.status_code == 200
    assert res.json()["data"]["purpose"] == "login"

    res = client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "login"}
    )
    assert res.status_code == 200
    assert res.json()["msg"] == "Logged in successfully."
    assert res.json()["data"]["user"]["first_name"] == "Aman"


def test_login_unknown_mobile(client):
    res = client.post(f"{API}/login", json={"mobile_number": MOBILE})
    assert res.status_code == 404
    assert res.json()["msg"] == "No account found for this mobile number. Please register first."


def test_login_inactive_user(client, db):
    _register(client)
    db.execute(update(User).values(is_active=False))
    db.commit()
    assert client.post(f"{API}/login", json={"mobile_number": MOBILE}).status_code == 403


# ---- OTP rules ----


def test_verify_without_requesting(client):
    res = client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "login"}
    )
    assert res.status_code == 400
    assert res.json()["msg"] == "Please request an OTP first."


def test_wrong_otp_then_attempts_exhausted(client):
    client.post(f"{API}/register", json=DETAILS)
    wrong = {"mobile_number": MOBILE, "otp": "000000", "purpose": "register"}
    for _ in range(3):
        res = client.post(f"{API}/verify-otp", json=wrong)
        assert res.status_code == 401
        assert res.json()["field"] == "otp"
    # Even the right code is refused now.
    res = client.post(f"{API}/verify-otp", json=wrong | {"otp": MOCK_OTP})
    assert res.status_code == 429


def test_expired_otp(client, db):
    client.post(f"{API}/register", json=DETAILS)
    db.execute(update(OtpRequest).values(expires_at=datetime.now(UTC) - timedelta(seconds=1)))
    db.commit()
    res = client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "register"}
    )
    assert res.status_code == 401
    assert res.json()["msg"] == "OTP has expired. Please request a new one."


def test_otp_cannot_be_used_twice(client):
    _register(client)
    res = client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "register"}
    )
    assert res.status_code == 400


def test_otp_for_register_does_not_log_in(client):
    client.post(f"{API}/register", json=DETAILS)
    res = client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "login"}
    )
    assert res.status_code == 400


def test_resend_cooldown_and_resend(client, db):
    client.post(f"{API}/register", json=DETAILS)
    res = client.post(f"{API}/resend-otp", json={"mobile_number": MOBILE, "purpose": "register"})
    assert res.status_code == 429
    assert res.json()["msg"] == "Please wait before requesting another OTP."

    _allow_resend(db)
    assert (
        client.post(f"{API}/resend-otp", json={"mobile_number": MOBILE, "purpose": "register"}).status_code
        == 200
    )
    # The resent OTP still carries the registration details.
    assert _verify_register(client).json()["data"]["user"]["last_name"] == "Verma"


def _verify_register(client):
    return client.post(
        f"{API}/verify-otp", json={"mobile_number": MOBILE, "otp": MOCK_OTP, "purpose": "register"}
    )


def test_resend_without_request(client):
    res = client.post(f"{API}/resend-otp", json={"mobile_number": MOBILE, "purpose": "login"})
    assert res.status_code == 400


def test_hourly_limit(client, db):
    for _ in range(5):
        assert client.post(f"{API}/register", json=DETAILS).status_code == 200
        _allow_resend(db)
        # Keep them inside the last hour.
        db.execute(update(OtpRequest).values(created_at=datetime.now(UTC) - timedelta(minutes=5)))
        db.commit()
    res = client.post(f"{API}/register", json=DETAILS)
    assert res.status_code == 429
    assert res.json()["msg"] == "Too many OTP requests. Please try again after some time."


def test_sms_failure_is_503_and_leaves_no_otp(client, db, monkeypatch):
    def boom(*_):
        raise RuntimeError("provider down")

    monkeypatch.setattr("business_logic.sms._sns", lambda: type("C", (), {"publish": boom})())
    monkeypatch.setattr(get_settings(), "SMS_PROVIDER", "sns")
    res = client.post(f"{API}/register", json=DETAILS)
    assert res.status_code == 503
    assert "provider down" not in res.text
    assert db.scalar(select(OtpRequest)) is None


# ---- Tokens ----


def test_me_with_access_token(client):
    token = _register(client).json()["data"]["access_token"]
    res = client.get(f"{API}/me", headers={"Authorization": f"Bearer {token}"})
    assert res.status_code == 200
    assert res.json()["data"]["mobile_number"] == E164


def test_me_without_token(client):
    res = client.get(f"{API}/me")
    assert res.status_code == 401
    assert res.json()["msg"] == "Authorization token not provided."


def test_me_with_bad_token(client):
    assert client.get(f"{API}/me", headers={"Authorization": "Bearer nope"}).status_code == 403


def test_refresh_token_cannot_be_used_as_access_token(client):
    refresh = _register(client).json()["data"]["refresh_token"]
    assert client.get(f"{API}/me", headers={"Authorization": f"Bearer {refresh}"}).status_code == 403


def test_refresh(client):
    data = _register(client).json()["data"]
    res = client.post(f"{API}/refresh-token", json={"refresh_token": data["refresh_token"]})
    assert res.status_code == 200
    assert res.json()["data"]["access_token"]
    # An access token is not a refresh token.
    assert (
        client.post(f"{API}/refresh-token", json={"refresh_token": data["access_token"]}).status_code == 403
    )


def test_missing_body_names_the_body(client):
    res = client.post(f"{API}/login")
    assert res.status_code == 400
    assert res.json()["field"] == "body"


def test_health(client):
    assert client.get("/health").json() == {"status": "OK"}
