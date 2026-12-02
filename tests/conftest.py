import os
import tempfile

# Settings are read at import time, so the test environment goes in first.
_db_file = os.path.join(tempfile.mkdtemp(), "test.db")
os.environ.update(
    {
        "ENV": "local",
        "DEBUG": "false",
        "DATABASE_URL": f"sqlite:///{_db_file}",
        "SECRET_KEY": "test-secret-key-that-is-long-enough-for-hs256-signing",
        "SMS_PROVIDER": "mock",
        "OTP_MOCK_CODE": "123456",
        "OTP_RESEND_SECONDS": "30",
        "OTP_MAX_ATTEMPTS": "3",
        "OTP_MAX_PER_HOUR": "5",
    }
)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from database import Base, SessionLocal, engine  # noqa: E402
from main import app  # noqa: E402

MOCK_OTP = "123456"


@pytest.fixture(autouse=True)
def _fresh_db():
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def db():
    session = SessionLocal()
    yield session
    session.close()
