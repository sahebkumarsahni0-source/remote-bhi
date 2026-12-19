import hashlib
import hmac
import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone
from rest_framework_simplejwt.token_blacklist.models import OutstandingToken, BlacklistedToken
from rest_framework_simplejwt.tokens import RefreshToken

from apps.connections.models import ConsentRecord
from .models import LoginHistory, OTPVerification, RegisteredDevice, User, UserProfile

logger = logging.getLogger(__name__)


def hash_otp(code: str) -> str:
    return hashlib.sha256(code.encode("utf-8")).hexdigest()


def get_client_ip(request) -> str | None:
    if request is None:
        return None
    x_forwarded_for = request.META.get("HTTP_X_FORWARDED_FOR")
    if x_forwarded_for:
        return x_forwarded_for.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR")


def generate_and_store_otp(identifier: str, channel: str, purpose: str) -> tuple[OTPVerification, str]:
    """Generate a cryptographically secure 6-digit OTP, invalidate prior unused OTPs, and store hash."""
    normalized = identifier.strip().lower() if channel == OTPVerification.Channel.EMAIL else identifier.strip()

    OTPVerification.objects.filter(
        identifier=normalized,
        purpose=purpose,
        is_used=False,
    ).update(is_used=True)

    raw_code = f"{secrets.randbelow(1_000_000):06d}"
    expiry_minutes = getattr(settings, "OTP_EXPIRY_MINUTES", 5)
    max_attempts = getattr(settings, "OTP_MAX_ATTEMPTS", 5)

    otp_record = OTPVerification.objects.create(
        identifier=normalized,
        channel=channel,
        purpose=purpose,
        otp_hash=hash_otp(raw_code),
        expires_at=timezone.now() + timedelta(minutes=expiry_minutes),
        max_attempts=max_attempts,
    )

    # In production, integrate SMS gateway (e.g., MSG91 / Twilio) or SMTP/SES here.
    if settings.DEBUG:
        logger.info("[DEV OTP] %s (%s): %s", normalized, purpose, raw_code)

    return otp_record, raw_code


def verify_otp(identifier: str, purpose: str, raw_code: str) -> tuple[bool, str]:
    """Verify an OTP with constant-time comparison, expiry check, and brute-force attempt cap."""
    normalized = identifier.strip().lower() if "@" in identifier else identifier.strip()
    otp_record = (
        OTPVerification.objects.filter(
            identifier=normalized,
            purpose=purpose,
            is_used=False,
        )
        .order_by("-created_at")
        .first()
    )

    if not otp_record:
        return False, "No active OTP found. Please request a new one."

    if otp_record.is_expired:
        otp_record.is_used = True
        otp_record.save(update_fields=["is_used"])
        return False, "OTP has expired. Please request a new one."

    if otp_record.attempts >= otp_record.max_attempts:
        otp_record.is_used = True
        otp_record.save(update_fields=["is_used"])
        return False, "Maximum OTP verification attempts exceeded."

    expected_hash = otp_record.otp_hash
    provided_hash = hash_otp(raw_code.strip())

    if not hmac.compare_digest(expected_hash, provided_hash):
        otp_record.attempts += 1
        if otp_record.attempts >= otp_record.max_attempts:
            otp_record.is_used = True
        otp_record.save(update_fields=["attempts", "is_used"])
        return False, "Invalid OTP code."

    otp_record.is_used = True
    otp_record.save(update_fields=["is_used"])
    return True, "OTP verified successfully."


def get_tokens_for_user(user: User) -> dict:
    refresh = RefreshToken.for_user(user)
    refresh["role"] = user.role
    refresh["is_email_verified"] = user.is_email_verified
    refresh["is_phone_verified"] = user.is_phone_verified
    return {
        "refresh": str(refresh),
        "access": str(refresh.access_token),
    }


def record_login_event(
    *,
    user: User | None,
    identifier_attempted: str,
    login_method: str,
    request,
    success: bool,
    failure_reason: str = "",
    device: RegisteredDevice | None = None,
) -> LoginHistory:
    ip_address = get_client_ip(request)
    user_agent = request.META.get("HTTP_USER_AGENT", "")[:500] if request else ""

    is_suspicious = False
    if user is not None:
        recent_failures = LoginHistory.objects.filter(
            user=user,
            success=False,
            created_at__gte=timezone.now() - timedelta(minutes=15),
        ).count()
        if recent_failures >= 3:
            is_suspicious = True
        elif success and ip_address:
            prior_ips = set(
                LoginHistory.objects.filter(user=user, success=True)
                .exclude(ip_address__isnull=True)
                .values_list("ip_address", flat=True)[:10]
            )
            if prior_ips and ip_address not in prior_ips:
                is_suspicious = True

    return LoginHistory.objects.create(
        user=user,
        identifier_attempted=identifier_attempted,
        device=device,
        login_method=login_method,
        ip_address=ip_address,
        user_agent=user_agent,
        success=success,
        failure_reason=failure_reason,
        is_suspicious=is_suspicious,
    )


def blacklist_all_user_tokens(user: User) -> None:
    tokens = OutstandingToken.objects.filter(user=user)
    for token in tokens:
        BlacklistedToken.objects.get_or_create(token=token)


@transaction.atomic
def anonymize_and_delete_account(user: User, request=None) -> None:
    """DPDP Act 2023 compliant account deletion & PII anonymization."""
    ConsentRecord.objects.create(
        user=user,
        consent_type=ConsentRecord.ConsentType.ACCOUNT_DELETION,
        granted=True,
        policy_version=getattr(settings, "CURRENT_PRIVACY_POLICY_VERSION", "2026.1"),
        ip_address=get_client_ip(request),
        device_info=request.META.get("HTTP_USER_AGENT", "")[:255] if request else "",
    )

    blacklist_all_user_tokens(user)
    RegisteredDevice.objects.filter(user=user).update(is_active=False, fcm_token="")

    if hasattr(user, "profile"):
        profile: UserProfile = user.profile
        profile.full_name = ""
        profile.avatar_url = ""
        profile.save(update_fields=["full_name", "avatar_url", "updated_at"])

    user.email = None
    user.phone_number = None
    user.set_unusable_password()
    user.is_active = False
    user.is_deleted = True
    user.deleted_at = timezone.now()
    user.save()
