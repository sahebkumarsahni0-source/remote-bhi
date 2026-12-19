import uuid
from django.conf import settings
from django.db import models


class SupportAgent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="support_agent_profile"
    )
    employee_id = models.CharField(max_length=50, unique=True)
    department = models.CharField(max_length=80, default="Technical Support")
    is_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    max_concurrent_sessions = models.PositiveSmallIntegerField(default=3)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_support_agents"


class AdminAuditLog(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    admin_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="audit_logs"
    )
    action = models.CharField(max_length=100)
    target_type = models.CharField(max_length=50)
    target_id = models.CharField(max_length=100)
    reason = models.TextField(blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_admin_audit_logs"
        ordering = ["-created_at"]


class AbuseReport(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        INVESTIGATING = "INVESTIGATING", "Investigating"
        RESOLVED = "RESOLVED", "Resolved"
        DISMISSED = "DISMISSED", "Dismissed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="filed_reports"
    )
    reported_user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="abuse_reports_against"
    )
    session = models.ForeignKey(
        "connections.SupportSession",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="abuse_reports",
    )
    category = models.CharField(max_length=80)
    description = models.TextField()
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.OPEN)
    reviewed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_reports",
    )
    resolution_notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "rb_abuse_reports"
        ordering = ["-created_at"]


class ExternalAPIConfig(models.Model):
    """Admin-managed external API credentials (SMS, SMTP, FCM, STUN/TURN, Antivirus) - zero hardcoded keys."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)

    # SMS OTP Gateway (e.g. MSG91, Twilio, Fast2SMS)
    sms_provider = models.CharField(max_length=50, blank=True, default="MSG91")
    sms_api_key = models.CharField(max_length=255, blank=True, default="")
    sms_sender_id = models.CharField(max_length=30, blank=True, default="RMTBHI")
    sms_template_id = models.CharField(max_length=80, blank=True, default="")

    # Email SMTP
    smtp_host = models.CharField(max_length=150, blank=True, default="")
    smtp_port = models.PositiveIntegerField(default=587)
    smtp_username = models.CharField(max_length=150, blank=True, default="")
    smtp_password = models.CharField(max_length=255, blank=True, default="")
    smtp_from_email = models.EmailField(blank=True, default="noreply@remotebhi.in")

    # Firebase Cloud Messaging (FCM)
    fcm_project_id = models.CharField(max_length=120, blank=True, default="")
    fcm_server_key = models.TextField(blank=True, default="")

    # WebRTC STUN / TURN (Coturn)
    stun_url = models.CharField(max_length=255, default="stun:stun.l.google.com:19302")
    turn_url = models.CharField(max_length=255, blank=True, default="turn:turn.remotebhi.in:3478")
    turn_secret = models.CharField(max_length=255, blank=True, default="")

    # Optional Malware Scanning API (e.g. VirusTotal / ClamAV)
    malware_scan_provider = models.CharField(max_length=50, blank=True, default="LOCAL_SIGNATURE")
    malware_scan_api_key = models.CharField(max_length=255, blank=True, default="")

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "rb_external_api_config"

    @classmethod
    def get_active(cls):
        obj = cls.objects.order_by("-updated_at").first()
        if not obj:
            obj = cls.objects.create()
        return obj
