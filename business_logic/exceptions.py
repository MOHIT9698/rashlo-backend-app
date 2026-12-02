from business_logic.constants import Messages
from utilis.logger import logger


class CustomException(Exception):
    """An error answered as {"msg", "status": false[, "field"]} with the message's HTTP code.

    Details live on the instance, never the class, so one request's error can
    never leak into the next.
    """

    default: Messages = Messages.SOMETHING_WENT_WRONG

    def __init__(self, msg: Messages | None = None, field: str | None = None):
        text, _, code = (msg or self.default).value
        self.status_code = code
        self.details = {"msg": text, "status": False}
        if field:
            self.details["field"] = field
        super().__init__(text)


class ServerException(CustomException):
    """Logs the underlying error with its traceback; the client only gets ``msg``."""

    def __init__(self, msg: Messages | None = None, error: BaseException | None = None):
        super().__init__(msg)
        if error is not None:
            logger.error("%s error=%s", self.details["msg"], type(error).__name__, exc_info=error)


class TokenExpired(CustomException):
    default = Messages.TOKEN_EXPIRED
