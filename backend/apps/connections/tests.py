from datetime import timedelta
from django.core.cache import cache
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import RegisteredDevice, User
from apps.accounts.services import get_tokens_for_user
from apps.notifications.models import Notification
from .models import ConnectionCode, ConsentRecord, SupportSession


class ConnectionSystemTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = User.objects.create_user(email="owner@example.com", password="OwnerPassword!26")
        self.helper = User.objects.create_user(email="agent@example.com", password="AgentPassword!26")
        self.owner_device = RegisteredDevice.objects.create(
            user=self.owner,
            device_uuid="owner-pixel-9",
            device_name="Owner Pixel 9",
            platform=RegisteredDevice.Platform.ANDROID,
        )
        self.helper_device = RegisteredDevice.objects.create(
            user=self.helper,
            device_uuid="helper-oneplus-12",
            device_name="Helper OnePlus 12",
            platform=RegisteredDevice.Platform.ANDROID,
        )

    def _auth(self, user):
        tokens = get_tokens_for_user(user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")

    def test_generate_single_use_and_accept_flow(self):
        # 1. Owner generates 6-digit code
        self._auth(self.owner)
        gen1 = self.client.post(
            reverse("connections:code-generate"),
            {"device_id": str(self.owner_device.id)},
            format="json",
        )
        self.assertEqual(gen1.status_code, status.HTTP_201_CREATED)
        code1 = gen1.data["code"]
        self.assertEqual(len(code1), 6)

        # Generating a second code revokes the first
        gen2 = self.client.post(
            reverse("connections:code-generate"),
            {"device_id": str(self.owner_device.id)},
            format="json",
        )
        self.assertEqual(gen2.status_code, status.HTTP_201_CREATED)
        code2 = gen2.data["code"]
        self.assertEqual(ConnectionCode.objects.get(id=gen1.data["id"]).status, ConnectionCode.Status.REVOKED)

        # 2. Helper requests connection using code2
        self._auth(self.helper)
        req1 = self.client.post(
            reverse("connections:connection-request"),
            {"code": code2, "helper_device_id": str(self.helper_device.id)},
            format="json",
        )
        self.assertEqual(req1.status_code, status.HTTP_201_CREATED)
        session_id = req1.data["session"]["id"]

        # Single-use check: reusing code2 must fail
        req_reuse = self.client.post(
            reverse("connections:connection-request"),
            {"code": code2, "helper_device_id": str(self.helper_device.id)},
            format="json",
        )
        self.assertEqual(req_reuse.status_code, status.HTTP_400_BAD_REQUEST)

        # 3. Non-owner (helper) cannot accept the session
        non_owner_resp = self.client.post(
            reverse("connections:session-respond", kwargs={"session_id": session_id}),
            {"action": "ACCEPT", "screen_share_consent_given": True},
            format="json",
        )
        self.assertEqual(non_owner_resp.status_code, status.HTTP_403_FORBIDDEN)

        # 4. Owner checks pending requests and cannot accept without screen_share_consent_given
        self._auth(self.owner)
        pending = self.client.get(reverse("connections:session-pending"))
        self.assertEqual(pending.status_code, status.HTTP_200_OK)
        self.assertEqual(len(pending.data), 1)

        no_consent = self.client.post(
            reverse("connections:session-respond", kwargs={"session_id": session_id}),
            {"action": "ACCEPT", "screen_share_consent_given": False},
            format="json",
        )
        self.assertEqual(no_consent.status_code, status.HTTP_400_BAD_REQUEST)

        # 5. Owner accepts with explicit consent
        accept_resp = self.client.post(
            reverse("connections:session-respond", kwargs={"session_id": session_id}),
            {"action": "ACCEPT", "screen_share_consent_given": True},
            format="json",
        )
        self.assertEqual(accept_resp.status_code, status.HTTP_200_OK)
        self.assertEqual(accept_resp.data["session"]["status"], SupportSession.Status.ACCEPTED)
        self.assertTrue(
            ConsentRecord.objects.filter(
                user=self.owner,
                session_id=session_id,
                consent_type=ConsentRecord.ConsentType.SCREEN_SHARE,
                granted=True,
            ).exists()
        )
        self.assertTrue(
            Notification.objects.filter(
                user=self.helper, notification_type=Notification.Type.CONNECTION_ACCEPTED
            ).exists()
        )

        # 6. State transitions: START -> PAUSE -> RESUME -> SET_QUALITY -> DISCONNECT
        for payload, expected_status in [
            ({"action": "START"}, SupportSession.Status.ACTIVE),
            ({"action": "PAUSE"}, SupportSession.Status.PAUSED),
            ({"action": "RESUME"}, SupportSession.Status.ACTIVE),
            ({"action": "SET_QUALITY", "resolution_quality": "720P"}, SupportSession.Status.ACTIVE),
        ]:
            st = self.client.post(
                reverse("connections:session-state", kwargs={"session_id": session_id}),
                payload,
                format="json",
            )
            self.assertEqual(st.status_code, status.HTTP_200_OK)
            self.assertEqual(st.data["status"], expected_status)

        # Record separate Accessibility consent
        acc_consent = self.client.post(
            reverse("connections:session-consent", kwargs={"session_id": session_id}),
            {"consent_type": ConsentRecord.ConsentType.ACCESSIBILITY_ASSIST, "granted": True},
            format="json",
        )
        self.assertEqual(acc_consent.status_code, status.HTTP_201_CREATED)

        # Immediate disconnect
        disc = self.client.post(
            reverse("connections:session-disconnect", kwargs={"session_id": session_id}),
            {"reason": "Issue resolved"},
            format="json",
        )
        self.assertEqual(disc.status_code, status.HTTP_200_OK)
        self.assertEqual(disc.data["session"]["status"], SupportSession.Status.ENDED)

    def test_expired_code_and_reject_flow(self):
        self._auth(self.owner)
        gen = self.client.post(
            reverse("connections:code-generate"),
            {"device_id": str(self.owner_device.id)},
            format="json",
        )
        code = gen.data["code"]
        ConnectionCode.objects.filter(id=gen.data["id"]).update(
            expires_at=timezone.now() - timedelta(seconds=10)
        )

        self._auth(self.helper)
        expired_req = self.client.post(
            reverse("connections:connection-request"),
            {"code": code},
            format="json",
        )
        self.assertEqual(expired_req.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("expired", expired_req.data["detail"].lower())

        # Generate fresh code & test REJECT
        self._auth(self.owner)
        gen2 = self.client.post(
            reverse("connections:code-generate"),
            {"device_id": str(self.owner_device.id)},
            format="json",
        )
        self._auth(self.helper)
        req2 = self.client.post(
            reverse("connections:connection-request"),
            {"code": gen2.data["code"]},
            format="json",
        )
        session_id = req2.data["session"]["id"]

        self._auth(self.owner)
        rej = self.client.post(
            reverse("connections:session-respond", kwargs={"session_id": session_id}),
            {"action": "REJECT"},
            format="json",
        )
        self.assertEqual(rej.status_code, status.HTTP_200_OK)
        self.assertEqual(rej.data["session"]["status"], SupportSession.Status.REJECTED)
        self.assertTrue(
            Notification.objects.filter(
                user=self.helper, notification_type=Notification.Type.CONNECTION_REJECTED
            ).exists()
        )

    def test_one_free_trial_session_then_subscription_required(self):
        # 1st connection request succeeds (free trial), gets accepted, then 2nd request without subscription returns 402
        self._auth(self.owner)
        gen1 = self.client.post(
            reverse("connections:code-generate"),
            {"device_id": str(self.owner_device.id)},
            format="json",
        )
        code1 = gen1.data["code"]

        self._auth(self.helper)
        req1 = self.client.post(
            reverse("connections:connection-request"),
            {"code": code1, "helper_device_id": str(self.helper_device.id)},
            format="json",
        )
        self.assertEqual(req1.status_code, status.HTTP_201_CREATED)
        session_id = req1.data["session"]["id"]

        self._auth(self.owner)
        self.client.post(
            reverse("connections:session-respond", kwargs={"session_id": session_id}),
            {"action": "ACCEPT", "screen_share_consent_given": True},
            format="json",
        )
        gen2 = self.client.post(
            reverse("connections:code-generate"),
            {"device_id": str(self.owner_device.id)},
            format="json",
        )
        code2 = gen2.data["code"]

        # 2nd request by same non-subscribed helper must be blocked with 402
        self._auth(self.helper)
        req2 = self.client.post(
            reverse("connections:connection-request"),
            {"code": code2, "helper_device_id": str(self.helper_device.id)},
            format="json",
        )
        self.assertEqual(req2.status_code, status.HTTP_402_PAYMENT_REQUIRED)
        self.assertEqual(req2.data["code"], "subscription_required")
