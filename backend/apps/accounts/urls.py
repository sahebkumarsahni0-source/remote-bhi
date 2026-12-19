from django.urls import path
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    AccountDeleteView,
    DeviceDeleteView,
    DeviceListView,
    DeviceRegisterView,
    EmailRegisterView,
    ForgotPasswordView,
    GoogleAuthView,
    LoginHistoryListView,
    LoginView,
    LogoutView,
    OTPLoginView,
    OTPSendView,
    OTPVerifyView,
    PhoneRegisterView,
    ResetPasswordView,
    UserProfileView,
)

app_name = "accounts"

urlpatterns = [
    # Registration & OTP
    path("register/email/", EmailRegisterView.as_view(), name="register-email"),
    path("register/phone/", PhoneRegisterView.as_view(), name="register-phone"),
    path("otp/send/", OTPSendView.as_view(), name="otp-send"),
    path("otp/verify/", OTPVerifyView.as_view(), name="otp-verify"),
    # Login, Token Refresh & Logout
    path("login/", LoginView.as_view(), name="login"),
    path("google/", GoogleAuthView.as_view(), name="login-google"),
    path("login/otp/", OTPLoginView.as_view(), name="login-otp"),
    path("token/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("logout/", LogoutView.as_view(), name="logout"),
    # Password Recovery
    path("password/forgot/", ForgotPasswordView.as_view(), name="password-forgot"),
    path("password/reset/", ResetPasswordView.as_view(), name="password-reset"),
    # Profile & Account Deletion
    path("profile/", UserProfileView.as_view(), name="profile"),
    path("account/delete/", AccountDeleteView.as_view(), name="account-delete"),
    # Device Management & Security History
    path("devices/register/", DeviceRegisterView.as_view(), name="device-register"),
    path("devices/", DeviceListView.as_view(), name="device-list"),
    path("devices/<uuid:device_id>/", DeviceDeleteView.as_view(), name="device-delete"),
    path("login-history/", LoginHistoryListView.as_view(), name="login-history"),
]
