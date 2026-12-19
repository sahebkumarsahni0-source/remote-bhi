import uuid
from django.conf import settings
from django.db import models


class ConnectionCode(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        USED = "USED", "Used"
        EXPIRED = "EXPIRED", "Expired"
        REVOKED = "REVOKED", "Revoked"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    code = models.CharField(max_length=6, db_index=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="connection_codes"
    )
    device = models.ForeignKey(
        "accounts.RegisteredDevice", on_delete=models.CASCADE, related_name="connection_codes"
    )
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.ACTIVE)
    expires_at = models.DateTimeField()
    failed_attempts = models.PositiveSmallIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_connection_codes"
        ordering = ["-created_at"]


class SupportSession(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending Owner Acceptance"
        ACCEPTED = "ACCEPTED", "Accepted"
        ACTIVE = "ACTIVE", "Active"
        PAUSED = "PAUSED", "Paused"
        ENDED = "ENDED", "Ended"
        REJECTED = "REJECTED", "Rejected"
        TERMINATED = "TERMINATED", "Terminated by Admin"

    class Quality(models.TextChoices):
        AUTO = "AUTO", "Auto"
        HD_720P = "720P", "720p"
        SD_480P = "480P", "480p"
        LOW_360P = "360P", "360p"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    connection_code = models.OneToOneField(
        ConnectionCode, on_delete=models.SET_NULL, null=True, related_name="session"
    )
    host_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="hosted_sessions"
    )
    host_device = models.ForeignKey(
        "accounts.RegisteredDevice", on_delete=models.CASCADE, related_name="hosted_sessions"
    )
    helper_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="assisted_sessions"
    )
    helper_device = models.ForeignKey(
        "accounts.RegisteredDevice",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assisted_sessions",
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    resolution_quality = models.CharField(
        max_length=10, choices=Quality.choices, default=Quality.AUTO
    )
    started_at = models.DateTimeField(null=True, blank=True)
    ended_at = models.DateTimeField(null=True, blank=True)
    end_reason = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_support_sessions"
        ordering = ["-created_at"]


class ConsentRecord(models.Model):
    class ConsentType(models.TextChoices):
        DPDP_ACCOUNT = "DPDP_ACCOUNT", "DPDP Account Data Consent"
        SCREEN_SHARE = "SCREEN_SHARE", "Live Screen Sharing Consent"
        ACCESSIBILITY_ASSIST = "ACCESSIBILITY_ASSIST", "Accessibility Interaction Consent"
        FILE_TRANSFER = "FILE_TRANSFER", "File Transfer Consent"
        ACCOUNT_DELETION = "ACCOUNT_DELETION", "Account Deletion Confirmation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="consent_records"
    )
    session = models.ForeignKey(
        SupportSession, on_delete=models.SET_NULL, null=True, blank=True, related_name="consents"
    )
    consent_type = models.CharField(max_length=30, choices=ConsentType.choices)
    granted = models.BooleanField(default=True)
    policy_version = models.CharField(max_length=20, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    device_info = models.CharField(max_length=255, blank=True, default="")
    recorded_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_consent_records"
        ordering = ["-recorded_at"]
