import uuid
from django.conf import settings
from django.db import models


class SubscriptionPlan(models.Model):
    class Tier(models.TextChoices):
        FREE = "FREE", "Free Plan"
        BASIC = "BASIC", "Basic Plan"
        PROFESSIONAL = "PROFESSIONAL", "Professional Plan"
        BUSINESS = "BUSINESS", "Business Plan"
        REMOTE_CONTROL = "REMOTE_CONTROL", "Remote Control Plan (₹999)"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    tier = models.CharField(max_length=20, choices=Tier.choices, unique=True)
    name = models.CharField(max_length=100)
    price_inr = models.DecimalField(max_digits=10, decimal_places=2, default=0)
    monthly_session_limit = models.PositiveIntegerField(default=5)
    max_file_size_mb = models.PositiveIntegerField(default=0)
    max_agents = models.PositiveIntegerField(default=1)
    features = models.JSONField(default=dict)
    is_active = models.BooleanField(default=True)

    class Meta:
        db_table = "rb_subscription_plans"

    def __str__(self):
        return f"{self.name} (INR {self.price_inr}/mo)"


class Subscription(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"
        PENDING = "PENDING", "Pending Payment"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="subscriptions"
    )
    plan = models.ForeignKey(SubscriptionPlan, on_delete=models.PROTECT)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    starts_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    auto_renew = models.BooleanField(default=True)
    razorpay_subscription_id = models.CharField(max_length=100, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_subscriptions"
        ordering = ["-created_at"]


class Payment(models.Model):
    class Method(models.TextChoices):
        UPI = "UPI", "UPI"
        CARD = "CARD", "Card"
        NETBANKING = "NETBANKING", "Net Banking"
        WALLET = "WALLET", "Wallet"

    class Status(models.TextChoices):
        CREATED = "CREATED", "Created"
        AUTHORIZED = "AUTHORIZED", "Authorized"
        CAPTURED = "CAPTURED", "Captured"
        FAILED = "FAILED", "Failed"
        REFUNDED = "REFUNDED", "Refunded"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="payments"
    )
    subscription = models.ForeignKey(
        Subscription, on_delete=models.SET_NULL, null=True, blank=True, related_name="payments"
    )
    amount_inr = models.DecimalField(max_digits=10, decimal_places=2)
    currency = models.CharField(max_length=5, default="INR")
    payment_method = models.CharField(max_length=20, choices=Method.choices, default=Method.UPI)
    razorpay_order_id = models.CharField(max_length=100, unique=True)
    razorpay_payment_id = models.CharField(max_length=100, blank=True, default="")
    razorpay_signature = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.CREATED)
    verified_server_side = models.BooleanField(default=False)
    invoice_number = models.CharField(max_length=64, unique=True, null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_payments"
        ordering = ["-created_at"]


class PaymentGatewayConfig(models.Model):
    """Admin-configurable Razorpay & Merchant UPI settings."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    razorpay_key_id = models.CharField(max_length=120, blank=True, default="")
    razorpay_key_secret = models.CharField(max_length=255, blank=True, default="")
    razorpay_webhook_secret = models.CharField(max_length=255, blank=True, default="")
    merchant_upi_id = models.CharField(max_length=120, blank=True, default="")
    merchant_display_name = models.CharField(max_length=120, default="Remote Bhi")
    is_live_mode = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "rb_payment_gateway_config"

    @classmethod
    def get_active(cls):
        obj = cls.objects.order_by("-updated_at").first()
        if not obj:
            obj = cls.objects.create()
        return obj
