"""Sends the OTP SMS. The only module that talks to the SMS provider."""

from functools import lru_cache

from business_logic.constants import Messages
from business_logic.exceptions import ServerException
from config import get_settings
from utilis.logger import logger


@lru_cache
def _sns():
    import boto3

    s = get_settings()
    return boto3.client(
        "sns",
        region_name=s.AWS_REGION,
        aws_access_key_id=s.AWS_ACCESS_KEY_ID,
        aws_secret_access_key=s.AWS_SECRET_ACCESS_KEY,
    )


def send_otp(mobile: str, code: str) -> None:
    settings = get_settings()
    text = (
        f"{code} is your {settings.APP_NAME} verification code. "
        f"It expires in {settings.OTP_EXPIRY_SECONDS // 60} minutes. Do not share it with anyone."
    )
    if settings.SMS_PROVIDER == "mock":
        # Never log the number or the code; the mock code is in .env.
        logger.info("sms.mock_sent")
        return

    attributes = {"AWS.SNS.SMS.SMSType": {"DataType": "String", "StringValue": "Transactional"}}
    if settings.SNS_SENDER_ID:
        attributes["AWS.SNS.SMS.SenderID"] = {"DataType": "String", "StringValue": settings.SNS_SENDER_ID}
    try:
        _sns().publish(PhoneNumber=mobile, Message=text, MessageAttributes=attributes)
    except Exception as e:
        raise ServerException(Messages.SMS_FAILED, error=e) from e
    logger.info("sms.sent provider=sns")
