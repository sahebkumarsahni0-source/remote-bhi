from django.urls import path

from .views import (
    CancelSubscriptionView,
    CheckoutOrderView,
    CurrentSubscriptionView,
    PaymentHistoryView,
    PlanListView,
    RazorpayWebhookView,
    VerifyPaymentView,
)

app_name = "subscriptions"

urlpatterns = [
    path("plans/", PlanListView.as_view(), name="plans"),
    path("current/", CurrentSubscriptionView.as_view(), name="current"),
    path("checkout/", CheckoutOrderView.as_view(), name="checkout"),
    path("verify-payment/", VerifyPaymentView.as_view(), name="verify-payment"),
    path("cancel/", CancelSubscriptionView.as_view(), name="cancel"),
    path("payments/", PaymentHistoryView.as_view(), name="payments"),
    path("webhook/", RazorpayWebhookView.as_view(), name="webhook"),
]
