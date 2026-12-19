from django.urls import path

from .views import (
    ActiveConnectionCodeView,
    GenerateConnectionCodeView,
    PendingRequestsView,
    RequestConnectionView,
    RevokeConnectionCodeView,
    SessionConsentView,
    SessionDetailView,
    SessionDisconnectView,
    SessionHistoryListView,
    SessionRespondView,
    SessionStateView,
)

app_name = "connections"

urlpatterns = [
    path("codes/generate/", GenerateConnectionCodeView.as_view(), name="code-generate"),
    path("codes/active/", ActiveConnectionCodeView.as_view(), name="code-active"),
    path("codes/revoke/", RevokeConnectionCodeView.as_view(), name="code-revoke"),
    path("request/", RequestConnectionView.as_view(), name="connection-request"),
    path("sessions/pending/", PendingRequestsView.as_view(), name="session-pending"),
    path("sessions/", SessionHistoryListView.as_view(), name="session-history"),
    path("sessions/<uuid:session_id>/", SessionDetailView.as_view(), name="session-detail"),
    path("sessions/<uuid:session_id>/respond/", SessionRespondView.as_view(), name="session-respond"),
    path("sessions/<uuid:session_id>/consent/", SessionConsentView.as_view(), name="session-consent"),
    path("sessions/<uuid:session_id>/state/", SessionStateView.as_view(), name="session-state"),
    path("sessions/<uuid:session_id>/disconnect/", SessionDisconnectView.as_view(), name="session-disconnect"),
]
