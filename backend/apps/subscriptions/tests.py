import hashlib
import hmac
import os
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import User
from apps.accounts.services import get_tokens_for_user
from apps.notifications.models import Notification


class SubscriptionAndPaymentTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(email="sub_user@example.com", password="SubPassword!26")
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {get_tokens_for_user(self.user)['access']}")

    def test_plans_checkout_and_server_side_razorpay_verification(self):
        plans_resp = self.client.get(reverse("subscriptions:plans"))
        self.assertEqual(plans_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(plans_resp.data), 5)

        checkout = self.client.post(
            reverse("subscriptions:checkout"),
            {"tier": "PROFESSIONAL", "payment_method": "UPI"},
            format="json",
        )
        self.assertEqual(checkout.status_code, status.HTTP_201_CREATED)
        order_id = checkout.data["payment"]["razorpay_order_id"]

        # Forged signature must be rejected
        forged = self.client.post(
            reverse("subscriptions:verify-payment"),
            {
                "tier": "PROFESSIONAL",
                "razorpay_order_id": order_id,
                "razorpay_payment_id": "pay_test_12345",
                "razorpay_signature": "invalid_signature",
            },
            format="json",
        )
        self.assertEqual(forged.status_code, status.HTTP_400_BAD_REQUEST)

        # Valid HMAC-SHA256 signature activates subscription and generates invoice
        secret = os.environ.get("RAZORPAY_KEY_SECRET", "dev_razorpay_secret")
        payment_id = "pay_test_98765"
        sig = hmac.new(secret.encode(), f"{order_id}|{payment_id}".encode(), hashlib.sha256).hexdigest()

        verify = self.client.post(
            reverse("subscriptions:verify-payment"),
            {
                "tier": "PROFESSIONAL",
                "razorpay_order_id": order_id,
                "razorpay_payment_id": payment_id,
                "razorpay_signature": sig,
            },
            format="json",
        )
        self.assertEqual(verify.status_code, status.HTTP_200_OK)
        self.assertTrue(verify.data["payment"]["verified_server_side"])
        self.assertTrue(verify.data["payment"]["invoice_number"].startswith("INV-RB-"))
        self.assertTrue(
            Notification.objects.filter(
                user=self.user, notification_type=Notification.Type.PAYMENT_CONFIRMED
            ).exists()
        )

    def test_admin_gets_remote_control_free(self):
        admin_user = User.objects.create_user(
            email="boss@remotebhi.in", password="BossPassword!26", role=User.Role.ADMIN, is_staff=True
        )
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {get_tokens_for_user(admin_user)['access']}")
        cur = self.client.get(reverse("subscriptions:current"))
        self.assertEqual(cur.status_code, status.HTTP_200_OK)
        self.assertTrue(cur.data["is_admin_free_tier"])
        self.assertTrue(cur.data["has_remote_control"])
