from rest_framework import serializers
from .models import Payment, Subscription, SubscriptionPlan


class SubscriptionPlanSerializer(serializers.ModelSerializer):
    class Meta:
        model = SubscriptionPlan
        fields = [
            "id",
            "tier",
            "name",
            "price_inr",
            "monthly_session_limit",
            "max_file_size_mb",
            "max_agents",
            "features",
        ]


class SubscriptionSerializer(serializers.ModelSerializer):
    plan = SubscriptionPlanSerializer(read_only=True)

    class Meta:
        model = Subscription
        fields = ["id", "plan", "status", "starts_at", "expires_at", "auto_renew", "created_at"]


class PaymentSerializer(serializers.ModelSerializer):
    class Meta:
        model = Payment
        fields = [
            "id",
            "amount_inr",
            "currency",
            "payment_method",
            "razorpay_order_id",
            "razorpay_payment_id",
            "status",
            "verified_server_side",
            "invoice_number",
            "created_at",
        ]


class CheckoutSerializer(serializers.Serializer):
    tier = serializers.ChoiceField(choices=SubscriptionPlan.Tier.choices)
    payment_method = serializers.ChoiceField(choices=Payment.Method.choices, default=Payment.Method.UPI)


class VerifyPaymentSerializer(serializers.Serializer):
    tier = serializers.ChoiceField(choices=SubscriptionPlan.Tier.choices)
    razorpay_order_id = serializers.CharField(max_length=100)
    razorpay_payment_id = serializers.CharField(max_length=100)
    razorpay_signature = serializers.CharField(max_length=255)
