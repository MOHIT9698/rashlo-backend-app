# Imports every domain's models so Alembic and the tests see every table.
from auth.models import OtpRequest, User  # noqa: F401
from customers.models import Address, TrustedShop  # noqa: F401
from orders.models import Order  # noqa: F401
from shops.models import Shop  # noqa: F401
