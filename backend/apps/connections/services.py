import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from apps.accounts.models import RegisteredDevice, User
from apps.accounts.services import get_client_ip
from apps.notifications.models import Notification
from .models import ConnectionCode, ConsentRecord, SupportSession


def _create_notification(user: User, notif_type: str, title: str, body: str, payload: dict | None = None):
    return Notification.objects.create(
        user=user,
        notification_type=notif_type,
        title=title,
        body=body,
        data_payload=payload or {},
    )


@transaction.atomic
def generate_connection_code(owner: User, device: RegisteredDevice) -> ConnectionCode:
    """Generate a unique 6-digit single-use connection code valid for 5 minutes."""
    now = timezone.now()
    # Revoke any previously active codes for this device
    ConnectionCode.objects.filter(
        owner=owner, device=device, status=ConnectionCode.Status.ACTIVE
    ).update(status=ConnectionCode.Status.REVOKED)

    # Ensure uniqueness among currently active, unexpired codes
    for _ in range(10):
        candidate = f"{secrets.randbelow(1_000_000):06d}"
        exists = ConnectionCode.objects.filter(
            code=candidate,
            status=ConnectionCode.Status.ACTIVE,
            expires_at__gt=now,
        ).exists()
        if not exists:
            expiry_minutes = getattr(settings, "CONNECTION_CODE_EXPIRY_MINUTES", 5)
            return ConnectionCode.objects.create(
                code=candidate,
                owner=owner,
                device=device,
                status=ConnectionCode.Status.ACTIVE,
                expires_at=now + timedelta(minutes=expiry_minutes),
            )
    raise RuntimeError("Failed to generate a unique connection code. Please retry.")


@transaction.atomic
def request_connection_with_code(
    *,
    code_str: str,
    helper_user: User,
    helper_device: RegisteredDevice | None = None,
    resolution_quality: str = SupportSession.Quality.AUTO,
) -> tuple[SupportSession | None, str]:
    """Validate a 6-digit code (single-use, 5-min TTL) and create a PENDING SupportSession."""
    now = timezone.now()
    conn_code = (
        ConnectionCode.objects.select_for_update()
        .filter(code=code_str.strip(), status=ConnectionCode.Status.ACTIVE)
        .order_by("-created_at")
        .first()
    )

    if not conn_code:
        return None, "Invalid or already used connection code."

    if conn_code.locked_until and conn_code.locked_until > now:
        return None, "Too many failed attempts on this code. Please generate a new code."

    if conn_code.expires_at <= now:
        conn_code.status = ConnectionCode.Status.EXPIRED
        conn_code.save(update_fields=["status"])
        return None, "Connection code has expired."

    if helper_device and helper_device.id == conn_code.device_id:
        return None, "Cannot connect a device to itself."

    # Mark code as USED immediately (single-use enforcement)
    conn_code.status = ConnectionCode.Status.USED
    conn_code.save(update_fields=["status"])

    session = SupportSession.objects.create(
        connection_code=conn_code,
        host_user=conn_code.owner,
        host_device=conn_code.device,
        helper_user=helper_user,
        helper_device=helper_device,
        status=SupportSession.Status.PENDING,
        resolution_quality=resolution_quality,
    )

    helper_label = (
        (helper_user.profile.full_name if hasattr(helper_user, "profile") else "") or helper_user.email or helper_user.phone_number or "Support User"
    )
    _create_notification(
        user=conn_code.owner,
        notif_type=Notification.Type.CONNECTION_REQUEST,
        title="Incoming Remote Support Request",
        body=f"{helper_label} is requesting to connect to {conn_code.device.device_name}.",
        payload={"session_id": str(session.id), "code": conn_code.code},
    )
    return session, "Connection request sent. Waiting for device owner approval."


@transaction.atomic
def respond_to_session(
    *,
    session: SupportSession,
    owner: User,
    action: str,
    screen_share_consent_given: bool = False,
    request=None,
) -> tuple[bool, str]:
    """Host device owner accepts or rejects a PENDING support session."""
    if session.host_user_id != owner.id:
        return False, "Only the device owner can accept or reject this request."

    if session.status != SupportSession.Status.PENDING:
        return False, f"Session is already {session.status}."

    if action == "REJECT":
        session.status = SupportSession.Status.REJECTED
        session.ended_at = timezone.now()
        session.end_reason = "Rejected by device owner"
        session.save(update_fields=["status", "ended_at", "end_reason"])
        _create_notification(
            user=session.helper_user,
            notif_type=Notification.Type.CONNECTION_REJECTED,
            title="Connection Request Rejected",
            body="The device owner declined your remote support request.",
            payload={"session_id": str(session.id)},
        )
        return True, "Connection request rejected."

    if not screen_share_consent_given:
        return False, "Explicit screen-sharing consent is required before accepting."

    ConsentRecord.objects.create(
        user=owner,
        session=session,
        consent_type=ConsentRecord.ConsentType.SCREEN_SHARE,
        granted=True,
        policy_version=getattr(settings, "CURRENT_PRIVACY_POLICY_VERSION", "2026.1"),
        ip_address=get_client_ip(request),
        device_info=session.host_device.device_name,
    )

    session.status = SupportSession.Status.ACCEPTED
    session.started_at = timezone.now()
    session.save(update_fields=["status", "started_at"])

    _create_notification(
        user=session.helper_user,
        notif_type=Notification.Type.CONNECTION_ACCEPTED,
        title="Connection Accepted",
        body=f"{session.host_device.device_name} accepted your remote support request.",
        payload={"session_id": str(session.id)},
    )
    return True, "Connection accepted. Ready for WebRTC signaling."


@transaction.atomic
def disconnect_session(
    *,
    session: SupportSession,
    actor: User,
    reason: str = "Disconnected by user",
    force_terminate: bool = False,
) -> tuple[bool, str]:
    """Immediately terminate an active, accepted, paused, or pending session."""
    is_participant = actor.id in (session.host_user_id, session.helper_user_id)
    is_admin = actor.role in (User.Role.ADMIN, User.Role.SUPER_ADMIN) or actor.is_staff

    if not (is_participant or is_admin):
        return False, "You are not authorized to disconnect this session."

    if session.status in (
        SupportSession.Status.ENDED,
        SupportSession.Status.REJECTED,
        SupportSession.Status.TERMINATED,
    ):
        return False, f"Session is already {session.status}."

    new_status = SupportSession.Status.TERMINATED if (force_terminate or (is_admin and not is_participant)) else SupportSession.Status.ENDED
    session.status = new_status
    session.ended_at = timezone.now()
    session.end_reason = reason[:255]
    session.save(update_fields=["status", "ended_at", "end_reason"])

    for target_user in {session.host_user, session.helper_user}:
        _create_notification(
            user=target_user,
            notif_type=Notification.Type.SESSION_ENDED,
            title="Support Session Ended",
            body=f"Session ended: {session.end_reason}",
            payload={"session_id": str(session.id), "status": new_status},
        )
    return True, "Session disconnected immediately."
