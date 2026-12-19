import uvicorn
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from fastapi.middleware.cors import CORSMiddleware

import models  # noqa: F401  -- registers every table
from business_logic.constants import Messages
from business_logic.exceptions import CustomException
from config import cors_config, get_settings
from routes import ROUTERS
from utilis.logger import logger

settings = get_settings()

if settings.ENV == "prod":
    app = FastAPI(title=f"{settings.APP_NAME} - APIs", docs_url=None, redoc_url=None, openapi_url=None)
else:
    app = FastAPI(
        title=f"{settings.APP_NAME} - APIs",
        docs_url="/api/v1/docs",
        openapi_url="/api/v1/openapi.json",
        swagger_ui_parameters={"displayRequestDuration": True},
    )

app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3002",
        "http://127.0.0.1:3002",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)
for router in ROUTERS:
    app.include_router(router, prefix="/api/v1")


class HealthCheck(BaseModel):
    status: str = "OK"


@app.get("/health", tags=["Health"], response_model=HealthCheck)
def get_health() -> HealthCheck:
    return HealthCheck()


def _request_line(request: Request) -> str:
    return f"{request.method} {request.url.path}"


@app.exception_handler(CustomException)
async def custom_exception_handler(request: Request, exc: CustomException):
    logger.info('"%s" %s: %s', _request_line(request), exc.status_code, exc.details["msg"])
    return JSONResponse(status_code=exc.status_code, content=exc.details)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    first = exc.errors()[0]
    field = ".".join(str(part) for part in first["loc"][1:])
    if not field and first["type"] != "value_error":
        field = str(first["loc"][0])  # e.g. the whole body is missing
    reason = first["msg"].removeprefix("Value error, ")
    # A rule across several fields (loc is just "body") already names them in its message.
    msg = f"{field} {reason}" if field else reason
    # The field and reason only: the submitted value may be a phone number or an OTP.
    logger.info('"%s" 400: %s', _request_line(request), msg)
    content = {"msg": msg, "status": False}
    if field:
        content["field"] = field
    return JSONResponse(status_code=400, content=content)


@app.exception_handler(SQLAlchemyError)
async def database_exception_handler(request: Request, exc: SQLAlchemyError):
    logger.error('"%s" database error=%s', _request_line(request), type(exc).__name__, exc_info=exc)
    msg, _, code = Messages.DATABASE_ERROR.value
    return JSONResponse(status_code=code, content={"msg": msg, "status": False})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.error('"%s" unhandled error=%s', _request_line(request), type(exc).__name__, exc_info=exc)
    msg, _, code = Messages.SOMETHING_WENT_WRONG.value
    return JSONResponse(status_code=code, content={"msg": msg, "status": False})


if __name__ == "__main__":
    uvicorn.run("main:app", reload=True)
