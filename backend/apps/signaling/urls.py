from django.urls import path
from .views import IceServersView

app_name = "signaling"

urlpatterns = [
    path("ice-servers/", IceServersView.as_view(), name="ice-servers"),
]
