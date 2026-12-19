from rest_framework import serializers
from .models import FileTransfer


class FileTransferInitiateSerializer(serializers.Serializer):
    file_name = serializers.CharField(max_length=255)
    mime_type = serializers.CharField(max_length=120)
    file_size_bytes = serializers.IntegerField(min_value=1)
    sha256_checksum = serializers.CharField(max_length=64, required=False, allow_blank=True, default="")


class FileTransferRespondSerializer(serializers.Serializer):
    action = serializers.ChoiceField(choices=["ACCEPT", "REJECT"])


class FileTransferSerializer(serializers.ModelSerializer):
    class Meta:
        model = FileTransfer
        fields = [
            "id",
            "session",
            "sender",
            "receiver",
            "file_name",
            "mime_type",
            "file_size_bytes",
            "sha256_checksum",
            "status",
            "scan_status",
            "created_at",
            "completed_at",
        ]
        read_only_fields = fields
