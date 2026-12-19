from django.utils import timezone
from rest_framework import serializers

from .models import ConnectionCode, ConsentRecord, SupportSession


class ConnectionCodeGenerateSerializer(serializers.Serializer):
    device_id = serializers.UUIDField()


class ConnectionCodeSerializer(serializers.ModelSerializer):
    device_name = serializers.CharField(source="device.device_name", read_only=True)
    seconds_remaining = serializers.SerializerMethodField()

    class Meta:
        model = ConnectionCode
        fields = [
            "id",
            "code",
            "device",
            "device_name",
            "status",
            "expires_at",
            "seconds_remaining",
            "created_at",
        ]
        read_only_fields = fields

    def get_seconds_remaining(self, obj) -> int:
        if obj.status != ConnectionCode.Status.ACTIVE:
            return 0
        delta = (obj.expires_at - timezone.now()).total_seconds()
        return max(0, int(delta))


class ConnectionRequestSerializer(serializers.Serializer):
    code = serializers.RegexField(regex=r"^\d{6}$", help_text="6-digit numeric connection code")
    helper_device_id = serializers.UUIDField(required=False, allow_null=True)
    resolution_quality = serializers.ChoiceField(
        choices=SupportSession.Quality.choices,
        default=SupportSession.Quality.AUTO,
    )


class SessionRespondSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["ACCEPT", "REJECT"])
    screen_share_consent_given = serializers.BooleanField(default=False)


class SessionConsentSerializer(serializers.Serializer):
    consent_type = serializers.ChoiceField(
        choices=[
            ConsentRecord.ConsentType.SCREEN_SHARE,
            ConsentRecord.ConsentType.ACCESSIBILITY_ASSIST,
            ConsentRecord.ConsentType.FILE_TRANSFER,
        ]
    )
    granted = serializers.BooleanField()


class SessionStateSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["START", "PAUSE", "RESUME", "SET_QUALITY"])
    resolution_quality = serializers.ChoiceField(
        choices=SupportSession.Quality.choices, required=False
    )


class SessionDisconnectSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=255, required=False, default="Disconnected by user")


class ConsentRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConsentRecord
        fields = ["id", "consent_type", "granted", "policy_version", "device_info", "recorded_at"]


class SupportSessionSerializer(serializers.ModelSerializer):
    host_device_name = serializers.CharField(source="host_device.device_name", read_only=True)
    helper_email = serializers.EmailField(source="helper_user.email", read_only=True, default=None)
    host_email = serializers.EmailField(source="host_user.email", read_only=True, default=None)
    consents = ConsentRecordSerializer(many=True, read_only=True)

    class Meta:
        model = SupportSession
        fields = [
            "id",
            "host_user",
            "host_email",
            "host_device",
            "host_device_name",
            "helper_user",
            "helper_email",
            "helper_device",
            "status",
            "resolution_quality",
            "started_at",
            "ended_at",
            "end_reason",
            "created_at",
            "consents",
        ]
        read_only_fields = fields
