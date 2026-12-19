from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from .models import LoginHistory, OTPVerification, RegisteredDevice, User
from .serializers import (
    AccountDeleteSerializer,
    EmailRegisterSerializer,
    ForgotPasswordSerializer,
    LoginHistorySerializer,
    LoginSerializer,
    LogoutSerializer,
    OTPLoginSerializer,
    OTPSendSerializer,
    OTPVerifySerializer,
    PhoneRegisterSerializer,
    RegisteredDeviceSerializer,
    ResetPasswordSerializer,
    UserProfileSerializer,
    UserSerializer,
)
from .services import (
    anonymize_and_delete_account,
    blacklist_all_user_tokens,
    generate_and_store_otp,
    get_tokens_for_user,
    record_login_event,
    verify_otp,
)


def _find_user_by_identifier(identifier: str) -> User | None:
    cleaned = identifier.strip()
    if "@" in cleaned:
        return User.objects.filter(email__iexact=cleaned.lower(), is_deleted=False).first()
    return User.objects.filter(phone_number=cleaned, is_deleted=False).first()


class EmailRegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(request=EmailRegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = EmailRegisterSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        _, raw_code = generate_and_store_otp(
            user.email, OTPVerification.Channel.EMAIL, OTPVerification.Purpose.REGISTER
        )
        tokens = get_tokens_for_user(user)
        payload = {
            "message": "Registration successful. Please verify your email OTP.",
            "user": UserSerializer(user).data,
            "tokens": tokens,
        }
        if settings.DEBUG:
            payload["dev_otp"] = raw_code
        return Response(payload, status=status.HTTP_201_CREATED)


class PhoneRegisterView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(request=PhoneRegisterSerializer, responses={201: UserSerializer})
    def post(self, request):
        serializer = PhoneRegisterSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        user = serializer.save()

        _, raw_code = generate_and_store_otp(
            user.phone_number, OTPVerification.Channel.PHONE, OTPVerification.Purpose.REGISTER
        )
        payload = {
            "message": "Account created. Verify the OTP sent to your mobile number.",
            "user": UserSerializer(user).data,
        }
        if settings.DEBUG:
            payload["dev_otp"] = raw_code
        return Response(payload, status=status.HTTP_201_CREATED)


class OTPSendView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "otp_send"

    @extend_schema(request=OTPSendSerializer)
    def post(self, request):
        serializer = OTPSendSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        identifier = serializer.validated_data["identifier"]
        channel = serializer.validated_data["channel"]
        purpose = serializer.validated_data["purpose"]

        _, raw_code = generate_and_store_otp(identifier, channel, purpose)
        payload = {"message": f"OTP sent via {channel.lower()}."}
        if settings.DEBUG:
            payload["dev_otp"] = raw_code
        return Response(payload, status=status.HTTP_200_OK)


class OTPVerifyView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "otp_verify"

    @extend_schema(request=OTPVerifySerializer)
    def post(self, request):
        serializer = OTPVerifySerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        identifier = serializer.validated_data["identifier"]
        purpose = serializer.validated_data["purpose"]
        otp_code = serializer.validated_data["otp_code"]

        ok, msg = verify_otp(identifier, purpose, otp_code)
        if not ok:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        user = _find_user_by_identifier(identifier)
        response_data = {"message": msg, "verified": True}

        if user:
            if "@" in identifier and not user.is_email_verified:
                user.is_email_verified = True
                user.save(update_fields=["is_email_verified", "updated_at"])
            elif "@" not in identifier and not user.is_phone_verified:
                user.is_phone_verified = True
                user.save(update_fields=["is_phone_verified", "updated_at"])

            if purpose in (OTPVerification.Purpose.REGISTER, OTPVerification.Purpose.LOGIN):
                if user.is_blocked or not user.is_active:
                    return Response(
                        {"detail": "This account is blocked or inactive."},
                        status=status.HTTP_403_FORBIDDEN,
                    )
                response_data["tokens"] = get_tokens_for_user(user)
                response_data["user"] = UserSerializer(user).data

        return Response(response_data, status=status.HTTP_200_OK)


class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth_login"

    @extend_schema(request=LoginSerializer)
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        identifier = serializer.validated_data["identifier"]
        password = serializer.validated_data["password"]
        device_uuid = serializer.validated_data.get("device_uuid", "")

        user = _find_user_by_identifier(identifier)
        if not user or not user.check_password(password):
            record_login_event(
                user=user,
                identifier_attempted=identifier,
                login_method=LoginHistory.Method.PASSWORD,
                request=request,
                success=False,
                failure_reason="Invalid credentials",
            )
            return Response(
                {"detail": "Invalid email/phone or password."},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if user.is_blocked or not user.is_active or user.is_deleted:
            record_login_event(
                user=user,
                identifier_attempted=identifier,
                login_method=LoginHistory.Method.PASSWORD,
                request=request,
                success=False,
                failure_reason="Account blocked or inactive",
            )
            return Response(
                {"detail": "Your account is suspended or inactive."},
                status=status.HTTP_403_FORBIDDEN,
            )

        device = None
        if device_uuid:
            device = RegisteredDevice.objects.filter(user=user, device_uuid=device_uuid).first()

        record_login_event(
            user=user,
            identifier_attempted=identifier,
            login_method=LoginHistory.Method.PASSWORD,
            request=request,
            success=True,
            device=device,
        )

        return Response(
            {
                "user": UserSerializer(user).data,
                "tokens": get_tokens_for_user(user),
            },
            status=status.HTTP_200_OK,
        )


class OTPLoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth_login"

    @extend_schema(request=OTPLoginSerializer)
    def post(self, request):
        serializer = OTPLoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        identifier = serializer.validated_data["identifier"]
        otp_code = serializer.validated_data["otp_code"]
        device_uuid = serializer.validated_data.get("device_uuid", "")

        user = _find_user_by_identifier(identifier)
        if not user:
            return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)

        ok, msg = verify_otp(identifier, OTPVerification.Purpose.LOGIN, otp_code)
        if not ok:
            record_login_event(
                user=user,
                identifier_attempted=identifier,
                login_method=LoginHistory.Method.OTP,
                request=request,
                success=False,
                failure_reason=msg,
            )
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        if user.is_blocked or not user.is_active:
            return Response({"detail": "Your account is suspended."}, status=status.HTTP_403_FORBIDDEN)

        device = None
        if device_uuid:
            device = RegisteredDevice.objects.filter(user=user, device_uuid=device_uuid).first()

        record_login_event(
            user=user,
            identifier_attempted=identifier,
            login_method=LoginHistory.Method.OTP,
            request=request,
            success=True,
            device=device,
        )
        return Response(
            {
                "user": UserSerializer(user).data,
                "tokens": get_tokens_for_user(user),
            },
            status=status.HTTP_200_OK,
        )


class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=LogoutSerializer)
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        try:
            token = RefreshToken(serializer.validated_data["refresh"])
            token.blacklist()
        except TokenError:
            return Response({"detail": "Invalid or expired refresh token."}, status=status.HTTP_400_BAD_REQUEST)

        device_uuid = serializer.validated_data.get("device_uuid")
        if device_uuid:
            RegisteredDevice.objects.filter(user=request.user, device_uuid=device_uuid).update(is_active=False)

        return Response({"message": "Logged out successfully."}, status=status.HTTP_200_OK)


class ForgotPasswordView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_scope = "otp_send"

    @extend_schema(request=ForgotPasswordSerializer)
    def post(self, request):
        serializer = ForgotPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        identifier = serializer.validated_data["identifier"]
        user = _find_user_by_identifier(identifier)

        payload = {"message": "If an account exists for this identifier, a reset OTP has been sent."}
        if user:
            channel = (
                OTPVerification.Channel.EMAIL if "@" in identifier else OTPVerification.Channel.PHONE
            )
            target = user.email if channel == OTPVerification.Channel.EMAIL else user.phone_number
            _, raw_code = generate_and_store_otp(
                target, channel, OTPVerification.Purpose.RESET_PASSWORD
            )
            if settings.DEBUG:
                payload["dev_otp"] = raw_code

        return Response(payload, status=status.HTTP_200_OK)


class ResetPasswordView(APIView):
    permission_classes = [permissions.AllowAny]

    @extend_schema(request=ResetPasswordSerializer)
    def post(self, request):
        serializer = ResetPasswordSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        identifier = serializer.validated_data["identifier"]
        otp_code = serializer.validated_data["otp_code"]
        new_password = serializer.validated_data["new_password"]

        user = _find_user_by_identifier(identifier)
        if not user:
            return Response({"detail": "Account not found."}, status=status.HTTP_404_NOT_FOUND)

        ok, msg = verify_otp(identifier, OTPVerification.Purpose.RESET_PASSWORD, otp_code)
        if not ok:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        user.set_password(new_password)
        user.save(update_fields=["password", "updated_at"])
        blacklist_all_user_tokens(user)

        return Response({"message": "Password reset successfully. Please log in again."}, status=status.HTTP_200_OK)


class UserProfileView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: UserSerializer})
    def get(self, request):
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)

    @extend_schema(request=UserProfileSerializer, responses={200: UserSerializer})
    def patch(self, request):
        serializer = UserProfileSerializer(request.user.profile, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(UserSerializer(request.user).data, status=status.HTTP_200_OK)


class DeviceRegisterView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=RegisteredDeviceSerializer, responses={200: RegisteredDeviceSerializer})
    def post(self, request):
        device_uuid = request.data.get("device_uuid", "").strip()
        if not device_uuid:
            return Response({"device_uuid": ["This field is required."]}, status=status.HTTP_400_BAD_REQUEST)

        existing = RegisteredDevice.objects.filter(user=request.user, device_uuid=device_uuid).first()
        serializer = RegisteredDeviceSerializer(existing, data=request.data, partial=bool(existing))
        serializer.is_valid(raise_exception=True)
        device = serializer.save(user=request.user, is_active=True)
        return Response(
            RegisteredDeviceSerializer(device).data,
            status=status.HTTP_200_OK if existing else status.HTTP_201_CREATED,
        )


class DeviceListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = RegisteredDeviceSerializer

    def get_queryset(self):
        return RegisteredDevice.objects.filter(user=self.request.user)


class DeviceDeleteView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def delete(self, request, device_id):
        device = get_object_or_404(RegisteredDevice, id=device_id, user=request.user)
        device.delete()
        return Response({"message": "Device removed successfully."}, status=status.HTTP_200_OK)


class LoginHistoryListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = LoginHistorySerializer

    def get_queryset(self):
        return LoginHistory.objects.filter(user=self.request.user)


class AccountDeleteView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=AccountDeleteSerializer)
    def post(self, request):
        serializer = AccountDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        user = request.user
        password = serializer.validated_data.get("password")
        otp_code = serializer.validated_data.get("otp_code")

        if password:
            if not user.check_password(password):
                return Response({"detail": "Incorrect password."}, status=status.HTTP_403_FORBIDDEN)
        elif otp_code:
            identifier = user.email or user.phone_number
            ok, msg = verify_otp(identifier, OTPVerification.Purpose.DELETE_ACCOUNT, otp_code)
            if not ok:
                return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        anonymize_and_delete_account(user, request=request)
        return Response(
            {"message": "Your account and personal data have been permanently deleted."},
            status=status.HTTP_200_OK,
        )


class GoogleAuthView(APIView):
    """Verify Google Sign-In ID token and sign in / register user automatically."""
    permission_classes = [permissions.AllowAny]
    throttle_scope = "auth_login"

    def post(self, request):
        import json as _json
        import urllib.parse as _urlparse
        import urllib.request as _urlreq

        id_token = (request.data.get("id_token") or "").strip()
        device_uuid = (request.data.get("device_uuid") or "").strip()
        if not id_token:
            return Response({"detail": "Google id_token is required."}, status=status.HTTP_400_BAD_REQUEST)

        token_url = "https://oauth2.googleapis.com/tokeninfo?" + _urlparse.urlencode({"id_token": id_token})
        try:
            with _urlreq.urlopen(token_url, timeout=15) as resp:
                info = _json.loads(resp.read().decode("utf-8"))
        except Exception as exc:
            return Response({"detail": f"Invalid Google token: {exc}"}, status=status.HTTP_401_UNAUTHORIZED)

        email = (info.get("email") or "").strip().lower()
        email_verified = str(info.get("email_verified", "")).lower() in ("true", "1")
        if not email or not email_verified:
            return Response({"detail": "Google account email is not verified."}, status=status.HTTP_401_UNAUTHORIZED)

        expected_aud = getattr(settings, "GOOGLE_OAUTH_CLIENT_ID", "")
        if expected_aud and info.get("aud") != expected_aud:
            return Response({"detail": "Google token audience mismatch."}, status=status.HTTP_401_UNAUTHORIZED)

        full_name = (info.get("name") or request.data.get("full_name") or email.split("@")[0]).strip()
        user = User.objects.filter(email__iexact=email, is_deleted=False).first()
        if not user:
            user = User.objects.create_user(
                email=email,
                password=None,
                full_name=full_name,
                dpdp_consent_accepted=True,
                is_email_verified=True,
            )
            user.set_unusable_password()
            user.save(update_fields=["password"])
        else:
            if not user.is_email_verified:
                user.is_email_verified = True
                user.save(update_fields=["is_email_verified", "updated_at"])

        if user.is_blocked or not user.is_active or user.is_deleted:
            return Response({"detail": "Your account is suspended or inactive."}, status=status.HTTP_403_FORBIDDEN)

        device = None
        if device_uuid:
            device = RegisteredDevice.objects.filter(user=user, device_uuid=device_uuid).first()

        record_login_event(
            user=user,
            identifier_attempted=email,
            login_method=LoginHistory.Method.PASSWORD,
            request=request,
            success=True,
            device=device,
        )
        return Response(
            {
                "user": UserSerializer(user).data,
                "tokens": get_tokens_for_user(user),
            },
            status=status.HTTP_200_OK,
        )
