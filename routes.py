from auth.routes import router as auth_router
from customers.routes import router as customer_router
from shops.routes import router as shop_router

# Every domain router; main.py registers them under /api/v1.
ROUTERS = [auth_router, customer_router, shop_router]
