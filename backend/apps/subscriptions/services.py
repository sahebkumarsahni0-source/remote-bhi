import hashlib
import hmac
import json
import os
import secrets
import urllib.error
import urllib.request
from datetime import timedelta
from decimal import Decimal

from django.db import transaction
from django.utils import timezone

from apps.connections.models import SupportSession
from apps.notifications.models import Notification
from .models import Payment, PaymentGatewayConfig, Subscription, SubscriptionPlan


DEFAULT_PLANS = [
    {
        "tier": SubscriptionPlan.Tier.FREE,
        "name": "Free Plan",
        "price_inr": Decimal("0.00"),
        "monthly_session_limit": 1,
        "max_file_size_mb": 10,
        "max_agents": 1,
        "features": {"screen_sharing": "1 Free Trial (HD)", "file_transfer": False, "priority_support": False},
    },
    {
        "tier": SubscriptionPlan.Tier.BASIC,
        "name": "Basic Plan",
        "price_inr": Decimal("99.00"),
        "monthly_session_limit": 30,
        "max_file_size_mb": 25,
        "max_agents": 1,
        "features": {"screen_sharing": "HD 720p", "file_transfer": True, "priority_support": False},
    },
    {
        "tier": SubscriptionPlan.Tier.PROFESSIONAL,
        "name": "Professional Plan",
        "price_inr": Decimal("199.00"),
        "monthly_session_limit": 150,
        "max_file_size_mb": 100,
        "max_agents": 1,
        "features": {"screen_sharing": "Full HD 1080p", "file_transfer": True, "priority_support": True},
    },
    {
        "tier": SubscriptionPlan.Tier.BUSINESS,
        "name": "Business Plan",
        "price_inr": Decimal("499.00"),
        "monthly_session_limit": 1000,
        "max_file_size_mb": 500,
        "max_agents": 10,
        "features": {"screen_sharing": "Full HD 1080p+", "file_transfer": True, "team_management": True, "reports": True, "remote_control": False},
    },
    {
        "tier": SubscriptionPlan.Tier.REMOTE_CONTROL,
        "name": "Remote Control Pro",
        "price_inr": Decimal("999.00"),
        "monthly_session_limit": 2000,
        "max_file_size_mb": 500,
        "max_agents": 10,
        "features": {"screen_sharing": "Full HD 1080p+ / QHD", "file_transfer": True, "remote_control": True, "priority_support": True},
    },
]

TRIAL_CONSUMING_STATUSES = (
    SupportSession.Status.ACCEPTED,
    SupportSession.Status.ACTIVE,
    SupportSession.Status.PAUSED,
    SupportSession.Status.ENDED,
    SupportSession.Status.TERMINATED,
)


def ensure_default_plans():
    for plan_data in DEFAULT_PLANS:
        SubscriptionPlan.objects.get_or_create(tier=plan_data["tier"], defaults=plan_data)


def _razorpay_post(path: str, payload: dict, key_id: str, key_secret: str) -> tuple[dict | None, str | None]:
    """Call Razorpay REST API directly using stdlib urllib with Basic Auth."""
    import base64

    url = f"https://api.razorpay.com/v1/{path.lstrip('/')}"
    auth_raw = f"{key_id}:{key_secret}".encode("utf-8")
    auth_header = base64.b64encode(auth_raw).decode("ascii")
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        method="POST",
        headers={
            "Authorization": f"Basic {auth_header}",
            "Content-Type": "application/json",
            "User-Agent": "RemoteBhi-Backend/1.1",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8")), None
    except urllib.error.HTTPError as e:
        body = ""
        try:
            body = e.read().decode("utf-8")
            err_json = json.loads(body)
            desc = err_json.get("error", {}).get("description") or body
        except Exception:
            desc = body or str(e)
        return None, f"Razorpay error ({e.code}): {desc}"
    except Exception as exc:
        return None, f"Razorpay connection error: {exc}"


def create_razorpay_order(user, plan: SubscriptionPlan, payment_method: str) -> Payment:
    """Create a pending server-side Payment record & real Razorpay order ID when keys are set."""
    cfg = PaymentGatewayConfig.get_active()
    local_ref = f"order_rb_{secrets.token_hex(8)}"
    order_id = local_ref

    key_id = (cfg.razorpay_key_id or "").strip()
    key_secret = (cfg.razorpay_key_secret or "").strip()
    if key_id and key_secret:
        rzp_order, _ = _razorpay_post(
            "orders",
            {
                "amount": int(plan.price_inr * 100),
                "currency": "INR",
                "receipt": local_ref,
                "notes": {
                    "order_id": local_ref,
                    "plan_tier": plan.tier,
                    "user_id": str(user.id),
                },
            },
            key_id,
            key_secret,
        )
        if rzp_order and rzp_order.get("id"):
            order_id = rzp_order["id"]

    return Payment.objects.create(
        user=user,
        amount_inr=plan.price_inr,
        currency="INR",
        payment_method=payment_method,
        razorpay_order_id=order_id,
        status=Payment.Status.CREATED,
        verified_server_side=False,
    )


def verify_razorpay_signature(order_id: str, payment_id: str, signature: str) -> bool:
    """Server-side HMAC-SHA256 verification of Razorpay payment signature."""
    cfg = PaymentGatewayConfig.get_active()
    secret = cfg.razorpay_key_secret or os.environ.get("RAZORPAY_KEY_SECRET", "dev_razorpay_secret")
    payload = f"{order_id}|{payment_id}".encode("utf-8")
    expected = hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, signature.strip())


@transaction.atomic
def activate_subscription_after_verification(
    *,
    user,
    plan: SubscriptionPlan,
    order_id: str,
    payment_id: str,
    signature: str,
) -> tuple[bool, str, Subscription | None, Payment | None]:
    payment = Payment.objects.select_for_update().filter(
        razorpay_order_id=order_id, user=user
    ).first()
    if not payment:
        return False, "Order not found.", None, None

    if payment.verified_server_side:
        return False, "Payment already verified.", payment.subscription, payment

    if not verify_razorpay_signature(order_id, payment_id, signature):
        payment.status = Payment.Status.FAILED
        payment.save(update_fields=["status"])
        return False, "Invalid Razorpay payment signature.", None, payment

    now = timezone.now()
    Subscription.objects.filter(user=user, status=Subscription.Status.ACTIVE).update(
        status=Subscription.Status.EXPIRED
    )

    subscription = Subscription.objects.create(
        user=user,
        plan=plan,
        status=Subscription.Status.ACTIVE,
        starts_at=now,
        expires_at=now + timedelta(days=30),
        auto_renew=True,
    )

    payment.subscription = subscription
    payment.razorpay_payment_id = payment_id
    payment.razorpay_signature = signature
    payment.status = Payment.Status.CAPTURED
    payment.verified_server_side = True
    payment.invoice_number = f"INV-RB-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
    payment.save()

    Notification.objects.create(
        user=user,
        notification_type=Notification.Type.PAYMENT_CONFIRMED,
        title="Subscription Activated",
        body=f"Your {plan.name} (INR {plan.price_inr}/mo) is active. Invoice: {payment.invoice_number}",
        data_payload={"subscription_id": str(subscription.id), "invoice_number": payment.invoice_number},
    )
    return True, "Payment verified server-side and subscription activated.", subscription, payment


def is_admin_free_user(user) -> bool:
    """Admin / Super Admin accounts get all features (including Remote Control) completely free."""
    return bool(
        user
        and user.is_authenticated
        and (user.is_staff or user.role in ("ADMIN", "SUPER_ADMIN"))
    )


def get_active_paid_subscription(user) -> Subscription | None:
    if not user or not user.is_authenticated:
        return None
    return (
        Subscription.objects.filter(
            user=user,
            status=Subscription.Status.ACTIVE,
            expires_at__gt=timezone.now(),
            plan__price_inr__gt=Decimal("0.00"),
        )
        .select_related("plan")
        .first()
    )


def get_helper_used_sessions_count(user) -> int:
    if not user or not user.is_authenticated:
        return 0
    return SupportSession.objects.filter(
        helper_user=user,
        status__in=TRIAL_CONSUMING_STATUSES,
    ).count()


def check_connection_allowance(user) -> tuple[bool, str, bool]:
    if is_admin_free_user(user):
        return True, "Admin Free Tier", True

    sub = get_active_paid_subscription(user)
    if sub:
        month_start = timezone.now().replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        monthly_used = SupportSession.objects.filter(
            helper_user=user,
            created_at__gte=month_start,
            status__in=TRIAL_CONSUMING_STATUSES,
        ).count()
        if monthly_used >= sub.plan.monthly_session_limit:
            return (
                False,
                f"Monthly limit ({sub.plan.monthly_session_limit} sessions) reached on {sub.plan.name}. Please upgrade.",
                False,
            )
        return True, sub.plan.name, sub.plan.tier == SubscriptionPlan.Tier.REMOTE_CONTROL

    used_count = get_helper_used_sessions_count(user)
    if used_count == 0:
        return True, "1 Free Trial Session", True

    return (
        False,
        "Your 1 free trial session is over. Please purchase a subscription plan to view and control screens.",
        False,
    )


def user_has_remote_control_access(user) -> bool:
    if is_admin_free_user(user):
        return True

    sub = get_active_paid_subscription(user)
    if sub:
        return sub.plan.tier == SubscriptionPlan.Tier.REMOTE_CONTROL

    return get_helper_used_sessions_count(user) <= 1


def create_razorpay_payment_link(user, plan: SubscriptionPlan, payment: Payment) -> tuple[str | None, str | None]:
    """Create a live Razorpay Payment Link using REST API. Returns (short_url, error_message)."""
    cfg = PaymentGatewayConfig.get_active()
    key_id = (cfg.razorpay_key_id or "").strip()
    key_secret = (cfg.razorpay_key_secret or "").strip()
    if not key_id or not key_secret:
        return None, "Razorpay Key ID & Secret are not configured in Admin Dashboard."

    payload = {
        "amount": int(plan.price_inr * 100),
        "currency": "INR",
        "description": f"Remote Bhi - {plan.name}",
        "reference_id": payment.razorpay_order_id,
        "customer": {
            "name": (getattr(user, "full_name", "") or "Remote Bhi User")[:60],
            "email": user.email or "user@remotebhi.in",
        },
        "notify": {"email": bool(user.email), "sms": False},
        "reminder_enable": False,
        "notes": {
            "order_id": payment.razorpay_order_id,
            "plan_tier": plan.tier,
            "user_id": str(user.id),
        },
    }
    resp, err = _razorpay_post("payment_links", payload, key_id, key_secret)
    if resp and resp.get("short_url"):
        return resp["short_url"], None
    return None, err or "Could not create Razorpay payment link."


@transaction.atomic
def activate_subscription_from_webhook(order_id: str, payment_id: str, plan_tier: str | None = None) -> bool:
    payment = Payment.objects.select_for_update().filter(razorpay_order_id=order_id).first()
    if not payment:
        return False
    if payment.verified_server_side:
        return True

    plan = None
    if plan_tier:
        plan = SubscriptionPlan.objects.filter(tier=plan_tier, is_active=True).first()
    if not plan:
        plan = SubscriptionPlan.objects.filter(price_inr=payment.amount_inr, is_active=True).first()
    if not plan:
        return False

    now = timezone.now()
    Subscription.objects.filter(user=payment.user, status=Subscription.Status.ACTIVE).update(
        status=Subscription.Status.EXPIRED
    )
    subscription = Subscription.objects.create(
        user=payment.user,
        plan=plan,
        status=Subscription.Status.ACTIVE,
        starts_at=now,
        expires_at=now + timedelta(days=30),
        auto_renew=True,
    )
    payment.subscription = subscription
    payment.razorpay_payment_id = payment_id or f"pay_wh_{secrets.token_hex(6)}"
    payment.status = Payment.Status.CAPTURED
    payment.verified_server_side = True
    payment.invoice_number = f"INV-RB-{now.strftime('%Y%m%d')}-{secrets.token_hex(3).upper()}"
    payment.save()

    Notification.objects.create(
        user=payment.user,
        notification_type=Notification.Type.PAYMENT_CONFIRMED,
        title="Subscription Activated",
        body=f"Your {plan.name} (INR {plan.price_inr}/mo) is now active!",
        data_payload={"subscription_id": str(subscription.id), "invoice_number": payment.invoice_number},
    )
    return True
