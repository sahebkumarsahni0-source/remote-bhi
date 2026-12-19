import base64
import hashlib
import hmac
import os
import time

from rest_framework import permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.admin_panel.models import ExternalAPIConfig


class IceServersView(APIView):
    """Returns STUN and time-limited Coturn TURN credentials from Admin-configured ExternalAPIConfig."""

    permission_classes = [permissions.IsAuthenticated]

    def get(self, request):
        cfg = ExternalAPIConfig.get_active()
        stun_url = cfg.stun_url or "stun:stun.l.google.com:19302"
        turn_url = cfg.turn_url or os.environ.get("TURN_SERVER_URL", "turn:turn.remotebhi.in:3478")
        turn_secret = cfg.turn_secret or os.environ.get("TURN_CREDENTIAL", "dev-turn-secret")

        ttl_seconds = 3600
        expiry = int(time.time()) + ttl_seconds
        username = f"{expiry}:{request.user.id}"
        digest = hmac.new(
            turn_secret.encode("utf-8"), username.encode("utf-8"), hashlib.sha1
        ).digest()
        credential = base64.b64encode(digest).decode("utf-8")

        ice_servers = [
            {"urls": [stun_url, "stun:stun1.l.google.com:19302"]},
            {
                "urls": [turn_url],
                "username": username,
                "credential": credential,
            },
        ]
        return Response({"ice_servers": ice_servers, "ttl_seconds": ttl_seconds}, status=status.HTTP_200_OK)
