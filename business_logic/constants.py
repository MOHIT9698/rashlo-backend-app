from enum import Enum


class Messages(Enum):
    """Every user-facing message as (msg, status, http_code)."""

    # Success
    OTP_SENT = "OTP sent successfully.", True, 200
    REGISTER_SUCCESS = "Registered successfully.", True, 201
    LOGIN_SUCCESS = "Logged in successfully.", True, 200
    TOKEN_REFRESHED = "Token refreshed successfully.", True, 200
    PROFILE_FETCHED = "Profile fetched successfully.", True, 200
    PROFILE_UPDATED = "Profile updated successfully.", True, 200
    ACCOUNT_DELETED = "Your account has been deleted permanently.", True, 200
    ADDRESSES_FETCHED = "Addresses fetched successfully.", True, 200
    ADDRESS_ADDED = "Address added successfully.", True, 201
    ADDRESS_UPDATED = "Address updated successfully.", True, 200
    ADDRESS_DELETED = "Address deleted successfully.", True, 200
    SHOPS_FETCHED = "Shops fetched successfully.", True, 200
    SHOP_FETCHED = "Shop fetched successfully.", True, 200
    SHOP_SAVED = "Shop saved successfully.", True, 200
    TRUSTED_SHOP_SET = "Trusted shop saved successfully.", True, 200
    TRUSTED_SHOP_REMOVED = "Trusted shop removed successfully.", True, 200

    # Register / login
    MOBILE_ALREADY_REGISTERED = "This mobile number is already registered. Please log in.", False, 409
    USER_NOT_FOUND = "No account found for this mobile number. Please register first.", False, 404
    ACCOUNT_INACTIVE = "Your account is inactive. Please contact support.", False, 403

    # OTP
    OTP_NOT_REQUESTED = "Please request an OTP first.", False, 400
    INVALID_OTP = "Invalid OTP! Please try again.", False, 401
    OTP_EXPIRED = "OTP has expired. Please request a new one.", False, 401
    OTP_ATTEMPTS_EXCEEDED = "Too many wrong attempts. Please request a new OTP.", False, 429
    OTP_RESEND_TOO_SOON = "Please wait before requesting another OTP.", False, 429
    OTP_LIMIT_REACHED = "Too many OTP requests. Please try again after some time.", False, 429
    SMS_FAILED = "We couldn't send the OTP right now. Please try again.", False, 503

    # Tokens
    TOKEN_NOT_PROVIDED = "Authorization token not provided.", False, 401
    TOKEN_EXPIRED = "Token Expired", False, 403

    # Roles
    CUSTOMERS_ONLY = "Only customer accounts can do this.", False, 403
    STORES_ONLY = "Only store accounts can do this.", False, 403

    # Addresses
    ADDRESS_NOT_FOUND = "Address not found.", False, 404
    ADDRESS_LIMIT_REACHED = "You can save up to 3 addresses. Delete one to add another.", False, 400
    DEFAULT_ADDRESS_REQUIRED = "Set another address as default instead.", False, 400

    # Shops
    SHOP_NOT_FOUND = "Shop not found.", False, 404
    SHOP_NOT_SET_UP = "You haven't set up your shop yet.", False, 404

    # Generic
    SOMETHING_WENT_WRONG = "Something went wrong. Please try again.", False, 500
    DATABASE_ERROR = "Database error.", False, 500
