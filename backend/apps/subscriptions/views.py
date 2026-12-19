from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import Payment, PaymentGatewayConfig, Subscription, SubscriptionPlan
from .serializers import (
    CheckoutSerializer,
    PaymentSerializer,
    SubscriptionPlanSerializer,
    SubscriptionSerializer,
    VerifyPaymentSerializer,
)
from .services import (
    activate_subscription_after_verification,
    check_connection_allowance,
    activate_subscription_from_webhook,
    create_razorpay_order,
    create_razorpay_payment_link,
    ensure_default_plans,
    get_helper_used_sessions_count,
    is_admin_free_user,
    user_has_remote_control_access,
)


class PlanListView(APIView):
    permission_classes = [permissions.AllowAny]

    def get(self, request):
        ensure_default_plans()
        plans = SubscriptionPlan.objects.filter(is_active=True).order_by("price_inr")
        return Response(SubscriptionPlanSerializer(plans, many=True).data, status=status.HTTP_200_OK)


class CurrentSubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        sub = (
            Subscription.objects.filter(
                user=request.user,
                status=Subscription.Status.ACTIVE,
                expires_at__gt=timezone.now(),
            )
            .select_related("plan")
            .first()
        )
        admin_free = is_admin_free_user(request.user)
        has_ctrl = user_has_remote_control_access(request.user)
        can_connect, allowance_label, _ = check_connection_allowance(request.user)
        used_count = get_helper_used_sessions_count(request.user)
        trial_remaining = 0 if (admin_free or sub or used_count > 0) else 1

        payload = {
            "active": bool(sub) or admin_free,
            "is_admin_free_tier": admin_free,
            "has_remote_control": has_ctrl,
            "can_request_session": can_connect,
            "free_trial_used": used_count,
            "free_trial_remaining": trial_remaining,
            "status_label": allowance_label,
            "subscription": SubscriptionSerializer(sub).data if sub else None,
        }
        return Response(payload, status=status.HTTP_200_OK)


class CheckoutOrderView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        ensure_default_plans()
        serializer = CheckoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        plan = get_object_or_404(SubscriptionPlan, tier=serializer.validated_data["tier"], is_active=True)
        payment = create_razorpay_order(
            request.user, plan, serializer.validated_data["payment_method"]
        )
        payment_url, payment_error = create_razorpay_payment_link(request.user, plan, payment)
        cfg = PaymentGatewayConfig.get_active()
        return Response(
            {
                "plan": SubscriptionPlanSerializer(plan).data,
                "payment": PaymentSerializer(payment).data,
                "payment_url": payment_url,
                "payment_error": payment_error,
                "gateway": {
                    "razorpay_key_id": cfg.razorpay_key_id,
                    "merchant_upi_id": cfg.merchant_upi_id,
                    "merchant_display_name": cfg.merchant_display_name,
                    "is_live_mode": cfg.is_live_mode,
                },
            },
            status=status.HTTP_201_CREATED,
        )


class VerifyPaymentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = VerifyPaymentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        plan = get_object_or_404(SubscriptionPlan, tier=data["tier"], is_active=True)
        ok, msg, sub, payment = activate_subscription_after_verification(
            user=request.user,
            plan=plan,
            order_id=data["razorpay_order_id"],
            payment_id=data["razorpay_payment_id"],
            signature=data["razorpay_signature"],
        )
        if not ok:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {
                "message": msg,
                "subscription": SubscriptionSerializer(sub).data,
                "payment": PaymentSerializer(payment).data,
            },
            status=status.HTTP_200_OK,
        )


class CancelSubscriptionView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        updated = Subscription.objects.filter(
            user=request.user, status=Subscription.Status.ACTIVE
        ).update(status=Subscription.Status.CANCELLED, auto_renew=False)
        return Response({"cancelled_count": updated}, status=status.HTTP_200_OK)


class PaymentHistoryView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = PaymentSerializer

    def get_queryset(self):
        return Payment.objects.filter(user=self.request.user)


class RazorpayWebhookView(APIView):
    permission_classes = [permissions.AllowAny]
    authentication_classes = []

    def post(self, request):
        import hashlib, hmac, json
        cfg = PaymentGatewayConfig.get_active()
        secret = cfg.razorpay_webhook_secret or ""
        sig = request.headers.get("X-Razorpay-Signature", "")
        if secret:
            expected = hmac.new(secret.encode("utf-8"), request.body, hashlib.sha256).hexdigest()
            if not hmac.compare_digest(expected, sig):
                return Response({"detail": "Invalid webhook signature"}, status=status.HTTP_400_BAD_REQUEST)

        try:
            payload = json.loads(request.body.decode("utf-8"))
        except Exception:
            return Response({"detail": "Invalid JSON"}, status=status.HTTP_400_BAD_REQUEST)

        event = payload.get("event", "")
        if event in ("payment_link.paid", "payment.captured", "order.paid"):
            p_entity = payload.get("payload", {}).get("payment", {}).get("entity", {})
            pl_entity = payload.get("payload", {}).get("payment_link", {}).get("entity", {})
            o_entity = payload.get("payload", {}).get("order", {}).get("entity", {})
            notes = p_entity.get("notes") or pl_entity.get("notes") or o_entity.get("notes") or {}
            candidate_ids = [
                p_entity.get("order_id"),
                o_entity.get("id"),
                pl_entity.get("reference_id"),
                notes.get("order_id"),
                o_entity.get("receipt"),
            ]
            payment_id = p_entity.get("id", "")
            plan_tier = notes.get("plan_tier")
            for oid in candidate_ids:
                if oid and activate_subscription_from_webhook(str(oid), payment_id, plan_tier):
                    break

        return Response({"status": "ok"}, status=status.HTTP_200_OK)
