import re

from config import get_settings

_E164 = re.compile(r"^\+[1-9]\d{7,14}$")
_INDIA = re.compile(r"^\+91[6-9]\d{9}$")


def normalize_mobile(value: str) -> str:
    """Return the number in E.164 (+919876543210).

    Accepts "9876543210", "+91 98765-43210", "919876543210"; a bare 10-digit
    number gets DEFAULT_COUNTRY_CODE. One stored format means one account per phone.
    """
    digits = re.sub(r"[\s\-()]", "", value or "")
    if re.fullmatch(r"\d{10}", digits):
        digits = get_settings().DEFAULT_COUNTRY_CODE + digits
    elif re.fullmatch(r"91\d{10}", digits):
        digits = "+" + digits
    if not _E164.fullmatch(digits) or (digits.startswith("+91") and not _INDIA.fullmatch(digits)):
        raise ValueError("must be a valid mobile number")
    return digits
