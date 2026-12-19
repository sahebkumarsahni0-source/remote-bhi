from django.contrib import admin
from .models import ConnectionCode, ConsentRecord, SupportSession


@admin.register(ConnectionCode)
class ConnectionCodeAdmin(admin.ModelAdmin):
    list_display = ("code", "owner", "device", "status", "expires_at", "created_at")
    list_filter = ("status",)


@admin.register(SupportSession)
class SupportSessionAdmin(admin.ModelAdmin):
    list_display = ("id", "host_user", "helper_user", "status", "resolution_quality", "started_at", "ended_at")
    list_filter = ("status", "resolution_quality")


@admin.register(ConsentRecord)
class ConsentRecordAdmin(admin.ModelAdmin):
    list_display = ("user", "consent_type", "granted", "policy_version", "recorded_at")
    list_filter = ("consent_type", "granted")
