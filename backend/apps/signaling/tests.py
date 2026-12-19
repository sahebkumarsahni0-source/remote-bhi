from asgiref.sync import sync_to_async
from channels.testing import WebsocketCommunicator
from django.test import TransactionTestCase, override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APIClient

from apps.accounts.models import RegisteredDevice, User
from apps.accounts.services import get_tokens_for_user
from apps.connections.models import SupportSession
from config.asgi import application


@override_settings(
    CHANNEL_LAYERS={"default": {"BACKEND": "channels.layers.InMemoryChannelLayer"}}
)
class WebRTCSignalingTests(TransactionTestCase):
    def setUp(self):
        self.owner = User.objects.create_user(email="host@example.com", password="HostPassword!26")
        self.helper = User.objects.create_user(email="helper@example.com", password="HelperPassword!26")
        self.outsider = User.objects.create_user(email="outsider@example.com", password="OutsiderPassword!26")

        self.host_device = RegisteredDevice.objects.create(
            user=self.owner,
            device_uuid="host-device-01",
            device_name="Host Phone",
            platform=RegisteredDevice.Platform.ANDROID,
        )
        self.pending_session = SupportSession.objects.create(
            host_user=self.owner,
            host_device=self.host_device,
            helper_user=self.helper,
            status=SupportSession.Status.PENDING,
        )
        self.accepted_session = SupportSession.objects.create(
            host_user=self.owner,
            host_device=self.host_device,
            helper_user=self.helper,
            status=SupportSession.Status.ACCEPTED,
        )

    def test_ice_servers_endpoint_requires_auth_and_returns_stun_turn(self):
        client = APIClient()
        unauth = client.get(reverse("signaling:ice-servers"))
        self.assertEqual(unauth.status_code, status.HTTP_401_UNAUTHORIZED)

        token = get_tokens_for_user(self.owner)["access"]
        client.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        resp = client.get(reverse("signaling:ice-servers"))
        self.assertEqual(resp.status_code, status.HTTP_200_OK)
        self.assertEqual(len(resp.data["ice_servers"]), 2)
        self.assertIn("credential", resp.data["ice_servers"][1])

    async def test_signaling_rejects_unauthenticated_outsider_and_pending_session(self):
        # 1. Unauthenticated rejected
        comm_anon = WebsocketCommunicator(
            application, f"/ws/signaling/{self.accepted_session.id}/"
        )
        connected, code = await comm_anon.connect()
        self.assertFalse(connected)
        self.assertEqual(code, 4401)

        # 2. Outsider rejected
        outsider_token = (await sync_to_async(get_tokens_for_user)(self.outsider))["access"]
        comm_out = WebsocketCommunicator(
            application, f"/ws/signaling/{self.accepted_session.id}/?token={outsider_token}"
        )
        connected, code = await comm_out.connect()
        self.assertFalse(connected)
        self.assertEqual(code, 4403)

        # 3. Pending (unaccepted) session rejected even for host
        owner_token = (await sync_to_async(get_tokens_for_user)(self.owner))["access"]
        comm_pending = WebsocketCommunicator(
            application, f"/ws/signaling/{self.pending_session.id}/?token={owner_token}"
        )
        connected, code = await comm_pending.connect()
        self.assertFalse(connected)
        self.assertEqual(code, 4403)

    async def test_signaling_relays_sdp_ice_and_assist_pointer_between_peers(self):
        owner_token = (await sync_to_async(get_tokens_for_user)(self.owner))["access"]
        helper_token = (await sync_to_async(get_tokens_for_user)(self.helper))["access"]

        host_ws = WebsocketCommunicator(
            application, f"/ws/signaling/{self.accepted_session.id}/?token={owner_token}"
        )
        helper_ws = WebsocketCommunicator(
            application, f"/ws/signaling/{self.accepted_session.id}/?token={helper_token}"
        )

        ok1, _ = await host_ws.connect()
        ok2, _ = await helper_ws.connect()
        self.assertTrue(ok1)
        self.assertTrue(ok2)

        # Host sends SDP offer -> Helper receives it (Host does not echo to self)
        await host_ws.send_json_to({"type": "sdp_offer", "sdp": "v=0\r\no=- 123 2 IN IP4 127.0.0.1"})
        received_by_helper = await helper_ws.receive_json_from()
        self.assertEqual(received_by_helper["type"], "sdp_offer")
        self.assertEqual(received_by_helper["sender_id"], str(self.owner.id))

        # Helper sends assist_pointer -> Host receives it
        await helper_ws.send_json_to({"type": "assist_pointer", "x": 0.45, "y": 0.72, "label": "Tap Settings"})
        received_by_host = await host_ws.receive_json_from()
        self.assertEqual(received_by_host["type"], "assist_pointer")
        self.assertEqual(received_by_host["label"], "Tap Settings")

        await host_ws.disconnect()
        await helper_ws.disconnect()

    async def test_remote_control_requires_999_plan_or_free_admin(self):
        # Prior ended session means free trial is already consumed; 2nd session without ₹999 plan is blocked
        await sync_to_async(SupportSession.objects.create)(
            host_user=self.owner,
            host_device=self.host_device,
            helper_user=self.helper,
            status=SupportSession.Status.ENDED,
        )
        owner_token = (await sync_to_async(get_tokens_for_user)(self.owner))["access"]
        helper_token = (await sync_to_async(get_tokens_for_user)(self.helper))["access"]

        host_ws = WebsocketCommunicator(
            application, f"/ws/signaling/{self.accepted_session.id}/?token={owner_token}"
        )
        helper_ws = WebsocketCommunicator(
            application, f"/ws/signaling/{self.accepted_session.id}/?token={helper_token}"
        )
        await host_ws.connect()
        await helper_ws.connect()

        await helper_ws.send_json_to({"type": "remote_tap", "x": 0.5, "y": 0.5})
        err = await helper_ws.receive_json_from()
        self.assertEqual(err["type"], "error")
        self.assertIn("999", err["detail"])

        await host_ws.disconnect()
        await helper_ws.disconnect()

        # Admin helper gets remote_tap relayed for free
        admin_helper = await sync_to_async(User.objects.create_user)(
            email="super@remotebhi.in", password="SuperPassword!26", role=User.Role.ADMIN, is_staff=True
        )
        admin_session = await sync_to_async(SupportSession.objects.create)(
            host_user=self.owner,
            host_device=self.host_device,
            helper_user=admin_helper,
            status=SupportSession.Status.ACCEPTED,
        )
        admin_token = (await sync_to_async(get_tokens_for_user)(admin_helper))["access"]
        host_ws2 = WebsocketCommunicator(
            application, f"/ws/signaling/{admin_session.id}/?token={owner_token}"
        )
        admin_ws = WebsocketCommunicator(
            application, f"/ws/signaling/{admin_session.id}/?token={admin_token}"
        )
        await host_ws2.connect()
        await admin_ws.connect()

        await admin_ws.send_json_to({"type": "remote_tap", "x": 0.3, "y": 0.8})
        relayed = await host_ws2.receive_json_from()
        self.assertEqual(relayed["type"], "remote_tap")
        self.assertEqual(relayed["x"], 0.3)

        await host_ws2.disconnect()
        await admin_ws.disconnect()
