from django.urls import path

from .views import (
    AbuseReportCreateView,
    AdminBlockUserView,
    AdminIntegrationsConfigView,
    AdminActiveCodesView,
    AdminOverviewView,
    AdminPaymentConfigView,
    AdminSubscriptionsView,
    AdminSecurityLogsView,
    AdminSessionListView,
    AdminTerminateSessionView,
    AdminUserListView,
)

app_name = "admin_panel"

urlpatterns = [
    path("overview/", AdminOverviewView.as_view(), name="overview"),
    path("active-codes/", AdminActiveCodesView.as_view(), name="active-codes"),
    path("users/", AdminUserListView.as_view(), name="users"),
    path("users/<uuid:user_id>/block/", AdminBlockUserView.as_view(), name="user-block"),
    path("sessions/", AdminSessionListView.as_view(), name="sessions"),
    path("sessions/<uuid:session_id>/terminate/", AdminTerminateSessionView.as_view(), name="session-terminate"),
    path("security/", AdminSecurityLogsView.as_view(), name="security"),
    path("abuse-reports/", AbuseReportCreateView.as_view(), name="abuse-report-create"),
    path("subscriptions/", AdminSubscriptionsView.as_view(), name="subscriptions"),
    path("payment-config/", AdminPaymentConfigView.as_view(), name="payment-config"),
    path("integrations/", AdminIntegrationsConfigView.as_view(), name="integrations"),
]
