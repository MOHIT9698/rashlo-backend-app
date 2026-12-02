# Imports every domain's models so Alembic and the tests see every table.
from auth.models import OtpRequest, User  # noqa: F401
