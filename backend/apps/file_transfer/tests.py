import tempfile
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import RegisteredDevice, User
from apps.accounts.services import get_tokens_for_user
from apps.connections.models import SupportSession
from .models import FileTransfer


@override_settings(MEDIA_ROOT=tempfile.gettempdir())
class FileTransferTests(APITestCase):
    def setUp(self):
        self.host = User.objects.create_user(email="host_ft@example.com", password="HostPassword!26")
        self.helper = User.objects.create_user(email="helper_ft@example.com", password="HelperPassword!26")
        self.device = RegisteredDevice.objects.create(
            user=self.host, device_uuid="ft-dev-01", device_name="Host Phone"
        )
        self.session = SupportSession.objects.create(
            host_user=self.host,
            host_device=self.device,
            helper_user=self.helper,
            status=SupportSession.Status.ACTIVE,
        )

    def _auth(self, user):
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {get_tokens_for_user(user)['access']}")

    def test_blocked_extension_and_consent_gated_upload_download(self):
        self._auth(self.helper)
        blocked = self.client.post(
            reverse("file_transfer:initiate", kwargs={"session_id": self.session.id}),
            {"file_name": "malware.apk", "mime_type": "application/vnd.android.package-archive", "file_size_bytes": 1024},
            format="json",
        )
        self.assertEqual(blocked.status_code, status.HTTP_400_BAD_REQUEST)

        # Initiate valid PDF transfer
        init_resp = self.client.post(
            reverse("file_transfer:initiate", kwargs={"session_id": self.session.id}),
            {"file_name": "guide.pdf", "mime_type": "application/pdf", "file_size_bytes": 128},
            format="json",
        )
        self.assertEqual(init_resp.status_code, status.HTTP_201_CREATED)
        tid = init_resp.data["id"]

        # Upload before receiver acceptance must fail
        pdf_file = SimpleUploadedFile("guide.pdf", b"%PDF-1.4\nRemote Bhi Guide", content_type="application/pdf")
        early_upload = self.client.post(
            reverse("file_transfer:upload", kwargs={"transfer_id": tid}),
            {"file": pdf_file},
            format="multipart",
        )
        self.assertEqual(early_upload.status_code, status.HTTP_400_BAD_REQUEST)

        # Receiver accepts
        self._auth(self.host)
        acc = self.client.post(
            reverse("file_transfer:respond", kwargs={"transfer_id": tid}),
            {"action": "ACCEPT"},
            format="json",
        )
        self.assertEqual(acc.status_code, status.HTTP_200_OK)

        # Sender uploads clean PDF
        self._auth(self.helper)
        pdf_file2 = SimpleUploadedFile("guide.pdf", b"%PDF-1.4\nRemote Bhi Guide", content_type="application/pdf")
        up = self.client.post(
            reverse("file_transfer:upload", kwargs={"transfer_id": tid}),
            {"file": pdf_file2},
            format="multipart",
        )
        self.assertEqual(up.status_code, status.HTTP_200_OK)
        self.assertEqual(up.data["status"], FileTransfer.Status.COMPLETED)
        self.assertEqual(up.data["scan_status"], FileTransfer.ScanStatus.CLEAN)

        # Receiver downloads
        self._auth(self.host)
        dl = self.client.get(reverse("file_transfer:download", kwargs={"transfer_id": tid}))
        self.assertEqual(dl.status_code, status.HTTP_200_OK)
