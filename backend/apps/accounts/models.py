import uuid
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.db import models
from django.utils import timezone


class UserManager(BaseUserManager):
    """Custom manager supporting registration via email, mobile number, or both."""

    def create_user(self, email=None, phone_number=None, password=None, **extra_fields):
        if not email and not phone_number:
            raise ValueError("A user must have either an email address or a phone number.")

        if email:
            email = self.normalize_email(email)
        if phone_number:
            phone_number = phone_number.strip()

        user = self.model(email=email, phone_number=phone_number, **extra_fields)
        if password:
            user.set_password(password)
        else:
            user.set_unusable_password()
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Superusers must have an email address.")
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        extra_fields.setdefault("is_active", True)
        extra_fields.setdefault("is_email_verified", True)
        extra_fields.setdefault("role", User.Role.SUPER_ADMIN)
        return self.create_user(email=email, password=password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    class Role(models.TextChoices):
        USER = "USER", "User"
        SUPPORT_AGENT = "SUPPORT_AGENT", "Support Agent"
        ADMIN = "ADMIN", "Admin"
        SUPER_ADMIN = "SUPER_ADMIN", "Super Admin"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField(unique=True, null=True, blank=True, db_index=True)
    phone_number = models.CharField(max_length=20, unique=True, null=True, blank=True, db_index=True)
    role = models.CharField(max_length=20, choices=Role.choices, default=Role.USER)

    is_email_verified = models.BooleanField(default=False)
    is_phone_verified = models.BooleanField(default=False)
    is_active = models.BooleanField(default=True)
    is_staff = models.BooleanField(default=False)

    is_blocked = models.BooleanField(default=False)
    blocked_reason = models.TextField(blank=True, default="")

    is_deleted = models.BooleanField(default=False)
    deleted_at = models.DateTimeField(null=True, blank=True)

    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    objects = UserManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    class Meta:
        db_table = "rb_users"
        ordering = ["-created_at"]

    def __str__(self):
        return self.email or self.phone_number or str(self.id)


class UserProfile(models.Model):
    class ThemePreference(models.TextChoices):
        SYSTEM = "SYSTEM", "System Default"
        LIGHT = "LIGHT", "Light"
        DARK = "DARK", "Dark"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    full_name = models.CharField(max_length=150, blank=True, default="")
    avatar_url = models.URLField(blank=True, default="")
    preferred_language = models.CharField(max_length=10, default="en")
    theme_preference = models.CharField(
        max_length=10, choices=ThemePreference.choices, default=ThemePreference.SYSTEM
    )

    # DPDP Act 2023 Explicit Consent Tracking
    dpdp_consent_given = models.BooleanField(default=False)
    dpdp_consent_timestamp = models.DateTimeField(null=True, blank=True)
    privacy_policy_version = models.CharField(max_length=20, blank=True, default="")
    terms_version = models.CharField(max_length=20, blank=True, default="")

    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "rb_user_profiles"

    def __str__(self):
        return f"Profile({self.user})"


class OTPVerification(models.Model):
    class Channel(models.TextChoices):
        PHONE = "PHONE", "Phone SMS"
        EMAIL = "EMAIL", "Email"

    class Purpose(models.TextChoices):
        REGISTER = "REGISTER", "Registration"
        LOGIN = "LOGIN", "Login"
        RESET_PASSWORD = "RESET_PASSWORD", "Reset Password"
        DELETE_ACCOUNT = "DELETE_ACCOUNT", "Delete Account"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    identifier = models.CharField(max_length=255, db_index=True)
    channel = models.CharField(max_length=10, choices=Channel.choices)
    purpose = models.CharField(max_length=20, choices=Purpose.choices)
    otp_hash = models.CharField(max_length=64)
    expires_at = models.DateTimeField()
    attempts = models.PositiveSmallIntegerField(default=0)
    max_attempts = models.PositiveSmallIntegerField(default=5)
    is_used = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_otp_verifications"
        indexes = [
            models.Index(fields=["identifier", "purpose", "is_used"]),
        ]

    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at


class RegisteredDevice(models.Model):
    class Platform(models.TextChoices):
        ANDROID = "ANDROID", "Android"
        WINDOWS = "WINDOWS", "Windows"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="devices")
    device_uuid = models.CharField(max_length=128)
    device_name = models.CharField(max_length=120)
    platform = models.CharField(max_length=20, choices=Platform.choices, default=Platform.ANDROID)
    manufacturer = models.CharField(max_length=80, blank=True, default="")
    model = models.CharField(max_length=80, blank=True, default="")
    os_version = models.CharField(max_length=40, blank=True, default="")
    app_version = models.CharField(max_length=30, blank=True, default="")
    fcm_token = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)
    last_seen_at = models.DateTimeField(auto_now=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_registered_devices"
        unique_together = ("user", "device_uuid")
        ordering = ["-last_seen_at"]

    def __str__(self):
        return f"{self.device_name} ({self.platform})"


class LoginHistory(models.Model):
    class Method(models.TextChoices):
        PASSWORD = "PASSWORD", "Password"
        OTP = "OTP", "OTP"
        REFRESH = "REFRESH", "Token Refresh"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        User, on_delete=models.SET_NULL, null=True, blank=True, related_name="login_history"
    )
    identifier_attempted = models.CharField(max_length=255)
    device = models.ForeignKey(
        RegisteredDevice, on_delete=models.SET_NULL, null=True, blank=True
    )
    login_method = models.CharField(max_length=20, choices=Method.choices, default=Method.PASSWORD)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.TextField(blank=True, default="")
    success = models.BooleanField(default=False)
    failure_reason = models.CharField(max_length=255, blank=True, default="")
    is_suspicious = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "rb_login_history"
        ordering = ["-created_at"]
