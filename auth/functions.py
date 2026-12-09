from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from auth.models import OtpPurpose, OtpRequest, User
from business_logic.constants import Messages
from business_logic.exceptions import CustomException
from business_logic.security import REFRESH, decode_token, hash_otp, issue_tokens, new_otp, otp_matches
from business_logic.sms import send_otp
from config import get_settings
from utilis.logger import logger


def _now() -> datetime:
    return datetime.now(UTC)


def _utc(value: datetime) -> datetime:
    # SQLite gives back naive datetimes; Postgres gives aware ones.
    return value if value.tzinfo else value.replace(tzinfo=UTC)


def _mask(mobile: str) -> str:
    return mobile[:3] + "*" * (len(mobile) - 7) + mobile[-4:]


def _user(db: Session, mobile: str) -> User | None:
    return db.scalar(select(User).where(User.mobile_number == mobile))


def _latest_otp(db: Session, mobile: str, purpose: OtpPurpose, lock: bool = False) -> OtpRequest | None:
    query = (
        select(OtpRequest)
        .where(OtpRequest.mobile_number == mobile, OtpRequest.purpose == purpose.value)
        .order_by(OtpRequest.created_at.desc(), OtpRequest.id.desc())
        .limit(1)
    )
    # Locked while verifying so two parallel requests cannot both use one code.
    return db.scalar(query.with_for_update() if lock else query)


def _issue_otp(db: Session, mobile: str, purpose: OtpPurpose, payload: dict | None = None) -> dict:
    settings = get_settings()
    now = _now()

    latest = _latest_otp(db, mobile, purpose)
    if latest and _utc(latest.created_at) > now - timedelta(seconds=settings.OTP_RESEND_SECONDS):
        raise CustomException(Messages.OTP_RESEND_TOO_SOON)

    sent_last_hour = db.scalar(
        select(func.count())
        .select_from(OtpRequest)
        .where(OtpRequest.mobile_number == mobile, OtpRequest.created_at >= now - timedelta(hours=1))
    )
    if sent_last_hour >= settings.OTP_MAX_PER_HOUR:
        raise CustomException(Messages.OTP_LIMIT_REACHED)

    code = new_otp()
    db.add(
        OtpRequest(
            mobile_number=mobile,
            purpose=purpose.value,
            code_hash=hash_otp(mobile, code),
            payload=payload,
            expires_at=now + timedelta(seconds=settings.OTP_EXPIRY_SECONDS),
            created_at=now,
        )
    )
    db.flush()
    try:
        send_otp(mobile, code)
    except Exception:
        # No SMS went out, so no row: the user can retry straight away.
        db.rollback()
        raise
    db.commit()
    logger.info("auth.otp.sent purpose=%s", purpose.value)
    return {
        "sent_to": _mask(mobile),
        "purpose": purpose,
        "expires_in": settings.OTP_EXPIRY_SECONDS,
        "resend_in": settings.OTP_RESEND_SECONDS,
    }


def start_registration(db: Session, mobile: str, details: dict) -> dict:
    """Step 1 of register: keep the details with a new OTP; the user is created only on verify."""
    if _user(db, mobile):
        raise CustomException(Messages.MOBILE_ALREADY_REGISTERED, field="mobile_number")
    return _issue_otp(db, mobile, OtpPurpose.REGISTER, payload=details)


def start_login(db: Session, mobile: str) -> dict:
    user = _user(db, mobile)
    if user is None:
        raise CustomException(Messages.USER_NOT_FOUND, field="mobile_number")
    if not user.is_active:
        raise CustomException(Messages.ACCOUNT_INACTIVE)
    return _issue_otp(db, mobile, OtpPurpose.LOGIN)


def resend_otp(db: Session, mobile: str, purpose: OtpPurpose) -> dict:
    latest = _latest_otp(db, mobile, purpose)
    if latest is None or latest.verified_at is not None:
        raise CustomException(Messages.OTP_NOT_REQUESTED)
    if purpose == OtpPurpose.REGISTER:
        return start_registration(db, mobile, latest.payload)
    return start_login(db, mobile)


def consume_otp(db: Session, mobile: str, code: str, purpose: OtpPurpose) -> OtpRequest:
    """Check ``code`` against the newest OTP for (mobile, purpose) and mark it used. The caller
    commits; a wrong code is committed here so the attempt counts."""
    settings = get_settings()
    now = _now()

    record = _latest_otp(db, mobile, purpose, lock=True)
    if record is None or record.verified_at is not None:
        raise CustomException(Messages.OTP_NOT_REQUESTED)
    if _utc(record.expires_at) <= now:
        raise CustomException(Messages.OTP_EXPIRED, field="otp")
    if record.attempts >= settings.OTP_MAX_ATTEMPTS:
        raise CustomException(Messages.OTP_ATTEMPTS_EXCEEDED)
    if not otp_matches(mobile, code, record.code_hash):
        record.attempts += 1
        db.commit()
        raise CustomException(Messages.INVALID_OTP, field="otp")

    record.verified_at = now
    return record


def send_delete_account_otp(db: Session, user: User) -> dict:
    """Step 1 of deleting an account: an OTP to the account's own number."""
    return _issue_otp(db, user.mobile_number, OtpPurpose.DELETE_ACCOUNT)


def verify_otp(db: Session, mobile: str, code: str, purpose: OtpPurpose) -> dict:
    """Step 2 of register and login: check the code, then create or find the user and issue tokens."""
    if purpose not in (OtpPurpose.REGISTER, OtpPurpose.LOGIN):
        # Defence in depth: the schema already refuses it. A delete-account OTP must never log in.
        raise CustomException(Messages.OTP_NOT_REQUESTED)
    record = consume_otp(db, mobile, code, purpose)
    now = record.verified_at
    if purpose == OtpPurpose.REGISTER:
        if _user(db, mobile):
            raise CustomException(Messages.MOBILE_ALREADY_REGISTERED, field="mobile_number")
        user = User(mobile_number=mobile, last_login_at=now, **record.payload)
        db.add(user)
    else:
        user = _user(db, mobile)
        if user is None:
            raise CustomException(Messages.USER_NOT_FOUND, field="mobile_number")
        if not user.is_active:
            raise CustomException(Messages.ACCOUNT_INACTIVE)
        user.last_login_at = now

    try:
        db.commit()
    except IntegrityError as e:
        # Two registrations for one number verified at the same moment.
        db.rollback()
        raise CustomException(Messages.MOBILE_ALREADY_REGISTERED, field="mobile_number") from e

    logger.info("auth.otp.verified purpose=%s user_id=%s", purpose.value, user.id)
    return {"user": user, **issue_tokens(user.id, user.user_type)}


def refresh_tokens(db: Session, refresh_token: str) -> dict:
    user = db.get(User, decode_token(refresh_token, REFRESH))
    if user is None:
        raise CustomException(Messages.TOKEN_EXPIRED)
    if not user.is_active:
        raise CustomException(Messages.ACCOUNT_INACTIVE)
    return issue_tokens(user.id, user.user_type)
