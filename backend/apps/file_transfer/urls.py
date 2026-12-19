from django.urls import path

from .views import (
    FileTransferCancelView,
    FileTransferDownloadView,
    FileTransferHistoryView,
    FileTransferInitiateView,
    FileTransferRespondView,
    FileTransferUploadView,
)

app_name = "file_transfer"

urlpatterns = [
    path("sessions/<uuid:session_id>/initiate/", FileTransferInitiateView.as_view(), name="initiate"),
    path("<uuid:transfer_id>/respond/", FileTransferRespondView.as_view(), name="respond"),
    path("<uuid:transfer_id>/upload/", FileTransferUploadView.as_view(), name="upload"),
    path("<uuid:transfer_id>/cancel/", FileTransferCancelView.as_view(), name="cancel"),
    path("<uuid:transfer_id>/download/", FileTransferDownloadView.as_view(), name="download"),
    path("history/", FileTransferHistoryView.as_view(), name="history"),
]
