from django.contrib import admin
from .models import LoginHistory, OTPVerification, RegisteredDevice, User, UserProfile


@admin.register(User)
class UserAdmin(admin.ModelAdmin):
    list_display = ("id", "email", "phone_number", "role", "is_active", "is_blocked", "is_deleted", "created_at")
    search_fields = ("email", "phone_number")
    list_filter = ("role", "is_active", "is_blocked", "is_deleted")


@admin.register(UserProfile)
class UserProfileAdmin(admin.ModelAdmin):
    list_display = ("user", "full_name", "dpdp_consent_given", "privacy_policy_version")


@admin.register(RegisteredDevice)
class RegisteredDeviceAdmin(admin.ModelAdmin):
    list_display = ("device_name", "user", "platform", "model", "os_version", "is_active", "last_seen_at")
    list_filter = ("platform", "is_active")


@admin.register(LoginHistory)
class LoginHistoryAdmin(admin.ModelAdmin):
    list_display = ("identifier_attempted", "login_method", "ip_address", "success", "is_suspicious", "created_at")
    list_filter = ("login_method", "success", "is_suspicious")


@admin.register(OTPVerification)
class OTPVerificationAdmin(admin.ModelAdmin):
    list_display = ("identifier", "channel", "purpose", "attempts", "is_used", "expires_at")
    list_filter = ("channel", "purpose", "is_used")
