import uuid
from django.conf import settings
from django.db import models


class FileTransfer(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Receiver Acceptance"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"
        TRANSFERRING = "TRANSFERRING", "Transferring"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"
        BLOCKED_MALWARE = "BLOCKED_MALWARE", "Blocked (Malware Detected)"

    class ScanStatus(models.TextChoices):
        PENDING = "PENDING", "Pending Scan"
        CLEAN = "CLEAN", "Clean"
        INFECTED = "INFECTED", "Infected"
        SKIPPED = "SKIPPED", "Skipped"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(
        "connections.SupportSession", on_delete=models.CASCADE, related_name="file_transfers"
    )
    sender = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="sent_files"
    )
    receiver = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="received_files"
    )
    file_name = models.CharField(max_length=255)
    mime_type = models.CharField(max_length=120)
    file_size_bytes = models.BigIntegerField()
    sha256_checksum = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    scan_status = models.CharField(
        max_length=15, choices=ScanStatus.choices, default=ScanStatus.PENDING
    )
    storage_path = models.CharField(max_length=500, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rb_file_transfers"
        ordering = ["-created_at"]
