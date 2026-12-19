from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import RegisteredDevice, User
from apps.accounts.services import get_tokens_for_user
from datetime import timedelta
from django.utils import timezone
from apps.connections.models import ConnectionCode, SupportSession
from .models import AdminAuditLog


class AdminPanelTests(APITestCase):
    def setUp(self):
        self.regular_user = User.objects.create_user(email="reg@example.com", password="RegPassword!26")
        self.admin_user = User.objects.create_user(
            email="admin@remotebhi.in", password="AdminPassword!26", role=User.Role.ADMIN, is_staff=True
        )
        self.device = RegisteredDevice.objects.create(
            user=self.regular_user, device_uuid="adm-dev-1", device_name="User Phone"
        )
        self.session = SupportSession.objects.create(
            host_user=self.regular_user,
            host_device=self.device,
            helper_user=self.admin_user,
            status=SupportSession.Status.ACTIVE,
        )

    def _auth(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {get_tokens_for_user(user)['access']}")

    def test_rbac_blocks_regular_user_and_allows_admin_audit_actions(self):
        self._auth(self.regular_user)
        forbidden = self.client.get(reverse("admin_panel:overview"))
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self._auth(self.admin_user)
        overview = self.client.get(reverse("admin_panel:overview"))
        self.assertEqual(overview.status_code, status.HTTP_200_OK)
        self.assertEqual(overview.data["active_connections"], 1)

        # Terminate abusive session -> writes AdminAuditLog
        term = self.client.post(
            reverse("admin_panel:session-terminate", kwargs={"session_id": self.session.id}),
            {"reason": "Abusive behavior reported"},
            format="json",
        )
        self.assertEqual(term.status_code, status.HTTP_200_OK)
        self.assertEqual(term.data["session"]["status"], SupportSession.Status.TERMINATED)

        # Block user -> writes AdminAuditLog
        block = self.client.post(
            reverse("admin_panel:user-block", kwargs={"user_id": self.regular_user.id}),
            {"action": "BLOCK", "reason": "Repeated abuse"},
            format="json",
        )
        self.assertEqual(block.status_code, status.HTTP_200_OK)
        self.assertTrue(block.data["is_blocked"])
        self.assertEqual(AdminAuditLog.objects.count(), 2)

    def test_admin_razorpay_upi_config_and_subscription_management(self):
        self._auth(self.regular_user)
        forbidden = self.client.get(reverse("admin_panel:payment-config"))
        self.assertEqual(forbidden.status_code, status.HTTP_403_FORBIDDEN)

        self._auth(self.admin_user)
        upd = self.client.put(
            reverse("admin_panel:payment-config"),
            {
                "razorpay_key_id": "rzp_live_remotebhi123",
                "razorpay_key_secret": "super_secret_razorpay_key_99",
                "merchant_upi_id": "remotebhi@okaxis",
                "merchant_display_name": "Remote Bhi Support",
                "is_live_mode": True,
            },
            format="json",
        )
        self.assertEqual(upd.status_code, status.HTTP_200_OK)
        self.assertEqual(upd.data["merchant_upi_id"], "remotebhi@okaxis")
        self.assertTrue(upd.data["has_key_secret"])
        self.assertNotIn("super_secret_razorpay_key_99", str(upd.data))
        self.assertTrue(AdminAuditLog.objects.filter(action="PAYMENT_CONFIG_UPDATED").exists())

        subs = self.client.get(reverse("admin_panel:subscriptions"))
        self.assertEqual(subs.status_code, status.HTTP_200_OK)

    def test_admin_external_api_integrations_config(self):
        self._auth(self.admin_user)
        resp = self.client.put(
            reverse("admin_panel:integrations"),
            {
                "sms_provider": "MSG91",
                "sms_api_key": "msg91_live_secret_key_88",
                "smtp_host": "smtp.gmail.com",
                "smtp_port": 587,
                "smtp_password": "smtp_app_password_123",
                "fcm_project_id": "remote-bhi-prod",
                "fcm_server_key": "fcm_secret_json_99",
                "turn_url": "turn:custom.remotebhi.in:3478",
                "turn_secret": "custom_turn_secret_77",
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertTrue(resp.data["has_sms_api_key"])
        self.assertTrue(resp.data["has_turn_secret"])
        self.assertNotIn("msg91_live_secret_key_88", str(resp.data))
        self.assertNotIn("custom_turn_secret_77", str(resp.data))

        # Verify IceServersView uses the Admin-saved custom TURN URL
        ice = self.client.get(reverse("signaling:ice-servers"))
        self.assertEqual(ice.status_code, status.HTTP_200_OK)
        self.assertEqual(ice.data["ice_servers"][1]["urls"][0], "turn:custom.remotebhi.in:3478")

    def test_admin_can_view_all_users_active_codes(self):
        ConnectionCode.objects.create(
            code="654321",
            owner=self.regular_user,
            device=self.device,
            status=ConnectionCode.Status.ACTIVE,
            expires_at=timezone.now() + timedelta(minutes=5),
        )
        self._auth(self.admin_user)
        resp = self.client.get(reverse("admin_panel:active-codes"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data["active_codes"]), 1)
        self.assertEqual(resp.data["active_codes"][0]["code"], "654321")
