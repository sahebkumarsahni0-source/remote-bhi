from channels.db import database_sync_to_async
from channels.generic.websocket import AsyncJsonWebsocketConsumer

from apps.connections.models import SupportSession
from apps.subscriptions.services import user_has_remote_control_access


REMOTE_CONTROL_SIGNAL_TYPES = {
    "remote_tap",
    "remote_swipe",
    "remote_scroll",
}

ALLOWED_SIGNAL_TYPES = {
    "sdp_offer",
    "offer",
    "viewer_ready",
    "answer",
    "pause",
    "resume",
    "stop",
    "sdp_answer",
    "ice_candidate",
    "quality_change",
    "pause_share",
    "resume_share",
    "stop_share",
    "assist_pointer",
    "assist_instruction",
    "clipboard_text",
} | REMOTE_CONTROL_SIGNAL_TYPES


SESSION_SIGNAL_BUFFER = {}


class SignalingConsumer(AsyncJsonWebsocketConsumer):
    """Consent-gated WebRTC signaling & remote control relay for a SupportSession."""

    async def connect(self):
        self.session_id = str(self.scope["url_route"]["kwargs"]["session_id"])
        self.group_name = f"session_{self.session_id}"
        user = self.scope.get("user")

        if not user or not user.is_authenticated:
            await self.close(code=4401)
            return

        allowed = await self._is_authorized_for_session(user.id, self.session_id)
        if not allowed:
            await self.close(code=4403)
            return

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        buf = SESSION_SIGNAL_BUFFER.get(self.session_id)
        if buf and buf.get("sender_id") != str(user.id):
            if buf.get("offer"):
                await self.send_json(buf["offer"])
            for cand in buf.get("ice", []):
                await self.send_json(cand)

    async def disconnect(self, close_code):
        if hasattr(self, "group_name"):
            await self.channel_layer.group_discard(self.group_name, self.channel_name)

    async def receive_json(self, content, **kwargs):
        msg_type = content.get("type")
        if msg_type not in ALLOWED_SIGNAL_TYPES:
            await self.send_json({"type": "error", "detail": "Unsupported signaling message type."})
            return

        user = self.scope["user"]
        if msg_type in REMOTE_CONTROL_SIGNAL_TYPES:
            has_ctrl = await self._has_remote_control(user)
            if not has_ctrl:
                await self.send_json(
                    {
                        "type": "error",
                        "detail": "Remote Control Pro (₹999/mo) subscription required.",
                    }
                )
                return

        if msg_type in ("offer", "sdp_offer"):
            SESSION_SIGNAL_BUFFER[self.session_id] = {"sender_id": str(user.id), "offer": dict(content), "ice": []}
        elif msg_type == "ice_candidate":
            buf = SESSION_SIGNAL_BUFFER.get(self.session_id)
            if buf and buf.get("sender_id") == str(user.id):
                buf["ice"].append(dict(content))
        elif msg_type in ("stop", "stop_share"):
            SESSION_SIGNAL_BUFFER.pop(self.session_id, None)

        await self.channel_layer.group_send(
            self.group_name,
            {
                "type": "relay.signal",
                "sender_channel": self.channel_name,
                "sender_id": str(user.id),
                "payload": content,
            },
        )

    async def relay_signal(self, event):
        if event["sender_channel"] == self.channel_name:
            return
        payload = dict(event["payload"])
        payload["sender_id"] = event["sender_id"]
        await self.send_json(payload)

    @database_sync_to_async
    def _has_remote_control(self, user) -> bool:
        return user_has_remote_control_access(user)

    @database_sync_to_async
    def _is_authorized_for_session(self, user_id, session_id: str) -> bool:
        session = SupportSession.objects.filter(id=session_id).first()
        if not session:
            return False
        if user_id not in (session.host_user_id, session.helper_user_id):
            return False
        return session.status in (
            SupportSession.Status.ACCEPTED,
            SupportSession.Status.ACTIVE,
            SupportSession.Status.PAUSED,
        )
