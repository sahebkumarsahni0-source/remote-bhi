from django.db.models import Q
from django.http import FileResponse
from django.shortcuts import get_object_or_404
from rest_framework import generics, permissions, status
from rest_framework.parsers import MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.connections.models import SupportSession
from apps.notifications.models import Notification
from .models import FileTransfer
from .serializers import (
    FileTransferInitiateSerializer,
    FileTransferRespondSerializer,
    FileTransferSerializer,
)
from .services import save_transfer_file, validate_file_metadata


class FileTransferInitiateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, session_id):
        session = get_object_or_404(SupportSession, id=session_id)
        if request.user.id not in (session.host_user_id, session.helper_user_id):
            return Response({"detail": "Not a participant of this session."}, status=status.HTTP_403_FORBIDDEN)

        if session.status not in (SupportSession.Status.ACCEPTED, SupportSession.Status.ACTIVE):
            return Response({"detail": "Session must be active to transfer files."}, status=status.HTTP_400_BAD_REQUEST)

        serializer = FileTransferInitiateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        ok, msg = validate_file_metadata(
            data["file_name"], data["mime_type"], data["file_size_bytes"], request.user
        )
        if not ok:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        receiver = session.helper_user if request.user.id == session.host_user_id else session.host_user
        transfer = FileTransfer.objects.create(
            session=session,
            sender=request.user,
            receiver=receiver,
            file_name=data["file_name"],
            mime_type=data["mime_type"],
            file_size_bytes=data["file_size_bytes"],
            sha256_checksum=data.get("sha256_checksum", ""),
            status=FileTransfer.Status.PENDING,
        )

        Notification.objects.create(
            user=receiver,
            notification_type=Notification.Type.FILE_RECEIVED,
            title="Incoming File Transfer Request",
            body=f"Accept or reject '{transfer.file_name}' ({transfer.file_size_bytes} bytes).",
            data_payload={"transfer_id": str(transfer.id), "session_id": str(session.id)},
        )
        return Response(FileTransferSerializer(transfer).data, status=status.HTTP_201_CREATED)


class FileTransferRespondView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, transfer_id):
        transfer = get_object_or_404(FileTransfer, id=transfer_id)
        if transfer.receiver_id != request.user.id:
            return Response({"detail": "Only the receiver can accept or reject this file."}, status=status.HTTP_403_FORBIDDEN)

        if transfer.status != FileTransfer.Status.PENDING:
            return Response({"detail": f"Transfer is already {transfer.status}."}, status=status.HTTP_400_BAD_REQUEST)

        serializer = FileTransferRespondSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        action = serializer.validated_data["action"]
        transfer.status = FileTransfer.Status.ACCEPTED if action == "ACCEPT" else FileTransfer.Status.REJECTED
        transfer.save(update_fields=["status"])
        return Response(FileTransferSerializer(transfer).data, status=status.HTTP_200_OK)


class FileTransferUploadView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    parser_classes = [MultiPartParser]

    def post(self, request, transfer_id):
        transfer = get_object_or_404(FileTransfer, id=transfer_id, sender=request.user)
        if transfer.status != FileTransfer.Status.ACCEPTED:
            return Response(
                {"detail": "Receiver must accept the file transfer before uploading."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        uploaded_file = request.FILES.get("file")
        if not uploaded_file:
            return Response({"detail": "No file uploaded."}, status=status.HTTP_400_BAD_REQUEST)

        updated = save_transfer_file(transfer, uploaded_file)
        code = (
            status.HTTP_400_BAD_REQUEST
            if updated.status == FileTransfer.Status.BLOCKED_MALWARE
            else status.HTTP_200_OK
        )
        return Response(FileTransferSerializer(updated).data, status=code)


class FileTransferCancelView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request, transfer_id):
        transfer = get_object_or_404(FileTransfer, id=transfer_id)
        if request.user.id not in (transfer.sender_id, transfer.receiver_id):
            return Response({"detail": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)
        if transfer.status in (FileTransfer.Status.COMPLETED, FileTransfer.Status.REJECTED, FileTransfer.Status.CANCELLED):
            return Response({"detail": f"Cannot cancel a {transfer.status} transfer."}, status=status.HTTP_400_BAD_REQUEST)

        transfer.status = FileTransfer.Status.CANCELLED
        transfer.save(update_fields=["status"])
        return Response(FileTransferSerializer(transfer).data, status=status.HTTP_200_OK)


class FileTransferDownloadView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def get(self, request, transfer_id):
        transfer = get_object_or_404(FileTransfer, id=transfer_id)
        if request.user.id not in (transfer.sender_id, transfer.receiver_id):
            return Response({"detail": "Not authorized."}, status=status.HTTP_403_FORBIDDEN)
        if transfer.status != FileTransfer.Status.COMPLETED or transfer.scan_status != FileTransfer.ScanStatus.CLEAN:
            return Response({"detail": "File is not available for download."}, status=status.HTTP_400_BAD_REQUEST)

        return FileResponse(open(transfer.storage_path, "rb"), as_attachment=True, filename=transfer.file_name)


class FileTransferHistoryView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = FileTransferSerializer

    def get_queryset(self):
        return FileTransfer.objects.filter(
            Q(sender=self.request.user) | Q(receiver=self.request.user)
        )
