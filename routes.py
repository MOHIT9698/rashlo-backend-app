from auth.routes import router as auth_router

# Every domain router; main.py registers them under /api/v1.
ROUTERS = [auth_router]
