import uuid
from django.conf import settings
from django.db import models


class Notification(models.Model):
    class Type(models.TextChoices):
        CONNECTION_REQUEST = "CONNECTION_REQUEST", "New Connection Request"
        CONNECTION_ACCEPTED = "CONNECTION_ACCEPTED", "Connection Accepted"
        CONNECTION_REJECTED = "CONNECTION_REJECTED", "Connection Rejected"
        SESSION_ENDED = "SESSION_ENDED", "Session Ended"
        FILE_RECEIVED = "FILE_RECEIVED", "File Received"
        SUBSCRIPTION_EXPIRY = "SUBSCRIPTION_EXPIRY", "Subscription Expiry"
        PAYMENT_CONFIRMED = "PAYMENT_CONFIRMED", "Payment Confirmation"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notifications"
    )
    notification_type = models.CharField(max_length=30, choices=Type.choices)
    title = models.CharField(max_length=150)
    body = models.TextField()
    data_payload = models.JSONField(default=dict, blank=True)
    is_read = models.BooleanField(default=False)
    fcm_message_id = models.CharField(max_length=255, blank=True, default="")
    sent_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_notifications"
        ordering = ["-sent_at"]
