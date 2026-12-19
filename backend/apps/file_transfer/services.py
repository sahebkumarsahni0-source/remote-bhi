import hashlib
import os
from pathlib import Path

from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.utils import timezone

from apps.connections.models import SupportSession
from apps.notifications.models import Notification
from apps.subscriptions.models import Subscription
from .models import FileTransfer

BLOCKED_EXTENSIONS = {".exe", ".bat", ".cmd", ".sh", ".apk", ".msi", ".vbs", ".ps1", ".dll"}
ALLOWED_MIME_PREFIXES = ("image/", "application/pdf", "text/plain", "application/msword", "application/vnd.openxmlformats-officedocument")
EICAR_TEST_SIGNATURE = b"EICAR-STANDARD-ANTIVIRUS-TEST-FILE"


def get_user_max_file_size_mb(user) -> int:
    active_sub = (
        Subscription.objects.filter(
            user=user, status=Subscription.Status.ACTIVE, expires_at__gt=timezone.now()
        )
        .select_related("plan")
        .order_by("-expires_at")
        .first()
    )
    if active_sub:
        return active_sub.plan.max_file_size_mb
    return 10  # Default 10 MB safe limit when no paid plan is active


def validate_file_metadata(file_name: str, mime_type: str, file_size_bytes: int, sender) -> tuple[bool, str]:
    ext = Path(file_name).suffix.lower()
    if ext in BLOCKED_EXTENSIONS:
        return False, f"File extension '{ext}' is blocked for security."

    if not any(mime_type.startswith(prefix) for prefix in ALLOWED_MIME_PREFIXES):
        return False, f"MIME type '{mime_type}' is not permitted."

    max_mb = get_user_max_file_size_mb(sender)
    max_bytes = max_mb * 1024 * 1024
    if file_size_bytes <= 0 or file_size_bytes > max_bytes:
        return False, f"File size exceeds your plan limit of {max_mb} MB."

    return True, "OK"


def scan_file_bytes(uploaded_file) -> tuple[str, str]:
    """Compute SHA-256 and run basic malware signature check (extensible to ClamAV)."""
    sha256 = hashlib.sha256()
    infected = False
    for chunk in uploaded_file.chunks():
        sha256.update(chunk)
        if EICAR_TEST_SIGNATURE in chunk:
            infected = True
    uploaded_file.seek(0)
    return sha256.hexdigest(), (
        FileTransfer.ScanStatus.INFECTED if infected else FileTransfer.ScanStatus.CLEAN
    )


def save_transfer_file(transfer: FileTransfer, uploaded_file) -> FileTransfer:
    checksum, scan_status = scan_file_bytes(uploaded_file)
    transfer.sha256_checksum = checksum
    transfer.scan_status = scan_status

    if scan_status == FileTransfer.ScanStatus.INFECTED:
        transfer.status = FileTransfer.Status.BLOCKED_MALWARE
        transfer.save(update_fields=["sha256_checksum", "scan_status", "status"])
        return transfer

    storage_dir = Path(settings.MEDIA_ROOT) / "secure_transfers" / str(transfer.session_id)
    storage_dir.mkdir(parents=True, exist_ok=True)
    fs = FileSystemStorage(location=str(storage_dir))
    safe_name = f"{transfer.id}_{os.path.basename(transfer.file_name)}"
    saved_name = fs.save(safe_name, uploaded_file)

    transfer.storage_path = str(storage_dir / saved_name)
    transfer.status = FileTransfer.Status.COMPLETED
    transfer.completed_at = timezone.now()
    transfer.save()

    Notification.objects.create(
        user=transfer.receiver,
        notification_type=Notification.Type.FILE_RECEIVED,
        title="File Transfer Completed",
        body=f"You received '{transfer.file_name}' securely.",
        data_payload={"transfer_id": str(transfer.id), "session_id": str(transfer.session_id)},
    )
    return transfer
