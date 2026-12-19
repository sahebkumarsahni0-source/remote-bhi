from django.urls import re_path
from .consumers import SignalingConsumer

websocket_urlpatterns = [
    re_path(r"^ws/signaling/(?P<session_id>[0-9a-f-]+)/$", SignalingConsumer.as_asgi()),
]
