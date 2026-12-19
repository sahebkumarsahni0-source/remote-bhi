import re
from django.conf import settings
from django.contrib.auth.password_validation import validate_password
from django.utils import timezone
from rest_framework import serializers

from apps.connections.models import ConsentRecord
from .models import LoginHistory, OTPVerification, RegisteredDevice, User, UserProfile
from .services import get_client_ip

PHONE_REGEX = re.compile(r"^\+?[1-9]\d{7,14}$")


class UserProfileSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserProfile
        fields = [
            "full_name",
            "avatar_url",
            "preferred_language",
            "theme_preference",
            "dpdp_consent_given",
            "dpdp_consent_timestamp",
            "privacy_policy_version",
            "terms_version",
            "updated_at",
        ]
        read_only_fields = [
            "dpdp_consent_given",
            "dpdp_consent_timestamp",
            "privacy_policy_version",
            "terms_version",
            "updated_at",
        ]


class UserSerializer(serializers.ModelSerializer):
    profile = UserProfileSerializer(read_only=True)

    class Meta:
        model = User
        fields = [
            "id",
            "email",
            "phone_number",
            "role",
            "is_email_verified",
            "is_phone_verified",
            "is_blocked",
            "created_at",
            "profile",
        ]
        read_only_fields = fields


class EmailRegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    phone_number = serializers.CharField(max_length=20, required=False, allow_blank=True, allow_null=True)
    dpdp_consent_given = serializers.BooleanField(required=False, default=True)
    dpdp_consent_accepted = serializers.BooleanField(required=False, default=True)

    def validate_email(self, value):
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return normalized

    def validate_phone_number(self, value):
        if not value:
            return None
        cleaned = value.strip()
        if not PHONE_REGEX.match(cleaned):
            raise serializers.ValidationError("Enter a valid phone number with country code (e.g. +919876543210).")
        if User.objects.filter(phone_number=cleaned).exists():
            raise serializers.ValidationError("An account with this phone number already exists.")
        return cleaned

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_dpdp_consent_given(self, value):
        if not value:
            raise serializers.ValidationError("Explicit consent to the Privacy Policy & Terms is required.")
        return value

    def create(self, validated_data):
        request = self.context.get("request")
        user = User.objects.create_user(
            email=validated_data["email"],
            phone_number=validated_data.get("phone_number"),
            password=validated_data["password"],
        )
        now = timezone.now()
        policy_ver = getattr(settings, "CURRENT_PRIVACY_POLICY_VERSION", "2026.1")
        terms_ver = getattr(settings, "CURRENT_TERMS_VERSION", "2026.1")

        UserProfile.objects.create(
            user=user,
            full_name=validated_data.get("full_name", ""),
            dpdp_consent_given=True,
            dpdp_consent_timestamp=now,
            privacy_policy_version=policy_ver,
            terms_version=terms_ver,
        )
        ConsentRecord.objects.create(
            user=user,
            consent_type=ConsentRecord.ConsentType.DPDP_ACCOUNT,
            granted=True,
            policy_version=policy_ver,
            ip_address=get_client_ip(request),
            device_info=request.META.get("HTTP_USER_AGENT", "")[:255] if request else "",
        )
        return user


class PhoneRegisterSerializer(serializers.Serializer):
    phone_number = serializers.CharField(max_length=20)
    full_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    dpdp_consent_given = serializers.BooleanField(required=False, default=True)
    dpdp_consent_accepted = serializers.BooleanField(required=False, default=True)

    def validate_phone_number(self, value):
        cleaned = value.strip()
        if not PHONE_REGEX.match(cleaned):
            raise serializers.ValidationError("Enter a valid phone number with country code (e.g. +919876543210).")
        if User.objects.filter(phone_number=cleaned).exists():
            raise serializers.ValidationError("An account with this phone number already exists.")
        return cleaned

    def validate_dpdp_consent_given(self, value):
        if not value:
            raise serializers.ValidationError("Explicit consent to the Privacy Policy & Terms is required.")
        return value

    def create(self, validated_data):
        request = self.context.get("request")
        user = User.objects.create_user(phone_number=validated_data["phone_number"])
        now = timezone.now()
        policy_ver = getattr(settings, "CURRENT_PRIVACY_POLICY_VERSION", "2026.1")
        terms_ver = getattr(settings, "CURRENT_TERMS_VERSION", "2026.1")

        UserProfile.objects.create(
            user=user,
            full_name=validated_data.get("full_name", ""),
            dpdp_consent_given=True,
            dpdp_consent_timestamp=now,
            privacy_policy_version=policy_ver,
            terms_version=terms_ver,
        )
        ConsentRecord.objects.create(
            user=user,
            consent_type=ConsentRecord.ConsentType.DPDP_ACCOUNT,
            granted=True,
            policy_version=policy_ver,
            ip_address=get_client_ip(request),
            device_info=request.META.get("HTTP_USER_AGENT", "")[:255] if request else "",
        )
        return user


class OTPSendSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)
    channel = serializers.ChoiceField(choices=OTPVerification.Channel.choices)
    purpose = serializers.ChoiceField(choices=OTPVerification.Purpose.choices)

    def validate(self, attrs):
        identifier = attrs["identifier"].strip()
        channel = attrs["channel"]
        if channel == OTPVerification.Channel.PHONE and not PHONE_REGEX.match(identifier):
            raise serializers.ValidationError({"identifier": "Invalid phone number format."})
        if channel == OTPVerification.Channel.EMAIL and "@" not in identifier:
            raise serializers.ValidationError({"identifier": "Invalid email address."})
        return attrs


class OTPVerifySerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)
    purpose = serializers.ChoiceField(choices=OTPVerification.Purpose.choices)
    otp_code = serializers.CharField(min_length=6, max_length=6)


class LoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255, help_text="Email or phone number")
    password = serializers.CharField(write_only=True)
    device_uuid = serializers.CharField(max_length=128, required=False, allow_blank=True)


class OTPLoginSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255, help_text="Email or phone number")
    otp_code = serializers.CharField(min_length=6, max_length=6)
    device_uuid = serializers.CharField(max_length=128, required=False, allow_blank=True)


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField()
    device_uuid = serializers.CharField(max_length=128, required=False, allow_blank=True)


class ForgotPasswordSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255, help_text="Registered email or phone number")


class ResetPasswordSerializer(serializers.Serializer):
    identifier = serializers.CharField(max_length=255)
    otp_code = serializers.CharField(min_length=6, max_length=6)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_new_password(self, value):
        validate_password(value)
        return value


class RegisteredDeviceSerializer(serializers.ModelSerializer):
    class Meta:
        model = RegisteredDevice
        fields = [
            "id",
            "device_uuid",
            "device_name",
            "platform",
            "manufacturer",
            "model",
            "os_version",
            "app_version",
            "fcm_token",
            "is_active",
            "last_seen_at",
            "created_at",
        ]
        read_only_fields = ["id", "is_active", "last_seen_at", "created_at"]


class LoginHistorySerializer(serializers.ModelSerializer):
    device_name = serializers.CharField(source="device.device_name", read_only=True, default=None)

    class Meta:
        model = LoginHistory
        fields = [
            "id",
            "identifier_attempted",
            "device_name",
            "login_method",
            "ip_address",
            "success",
            "failure_reason",
            "is_suspicious",
            "created_at",
        ]


class AccountDeleteSerializer(serializers.Serializer):
    confirm_deletion = serializers.BooleanField()
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    otp_code = serializers.CharField(min_length=6, max_length=6, required=False, allow_blank=True)

    def validate_confirm_deletion(self, value):
        if not value:
            raise serializers.ValidationError("You must explicitly confirm account deletion.")
        return value

    def validate(self, attrs):
        if not attrs.get("password") and not attrs.get("otp_code"):
            raise serializers.ValidationError("Provide either your password or an OTP code to delete your account.")
        return attrs
