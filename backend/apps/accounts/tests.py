from datetime import timedelta
from django.core.cache import cache
from django.test import override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.test import APITestCase

from apps.connections.models import ConsentRecord
from .models import LoginHistory, OTPVerification, RegisteredDevice, User


@override_settings(DEBUG=True)
class AuthenticationSystemTests(APITestCase):
    def setUp(self):
        cache.clear()

    def test_email_registration_requires_dpdp_consent(self):
        url = reverse("accounts:register-email")
        resp = self.client.post(
            url,
            {
                "email": "arjun@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Arjun Sharma",
                "dpdp_consent_given": False,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_400_BAD_REQUEST)

    def test_email_registration_and_otp_verification(self):
        url = reverse("accounts:register-email")
        resp = self.client.post(
            url,
            {
                "email": "priya@example.com",
                "password": "StrongPassword!2026",
                "full_name": "Priya Verma",
                "phone_number": "+919876543210",
                "dpdp_consent_given": True,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertIn("dev_otp", resp.data)
        self.assertIn("access", resp.data["tokens"])

        verify_url = reverse("accounts:otp-verify")
        verify_resp = self.client.post(
            verify_url,
            {
                "identifier": "priya@example.com",
                "purpose": OTPVerification.Purpose.REGISTER,
                "otp_code": resp.data["dev_otp"],
            },
            format="json",
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        user = User.objects.get(email="priya@example.com")
        self.assertTrue(user.is_email_verified)
        self.assertTrue(
            ConsentRecord.objects.filter(
                user=user, consent_type=ConsentRecord.ConsentType.DPDP_ACCOUNT, granted=True
            ).exists()
        )

    def test_phone_registration_and_otp_verification(self):
        url = reverse("accounts:register-phone")
        resp = self.client.post(
            url,
            {
                "phone_number": "+919811122233",
                "full_name": "Rohan Das",
                "dpdp_consent_given": True,
            },
            format="json",
        )
        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        otp = resp.data["dev_otp"]

        verify_resp = self.client.post(
            reverse("accounts:otp-verify"),
            {
                "identifier": "+919811122233",
                "purpose": OTPVerification.Purpose.REGISTER,
                "otp_code": otp,
            },
            format="json",
        )
        self.assertEqual(verify_resp.status_code, status.HTTP_200_OK)
        self.assertIn("tokens", verify_resp.data)
        user = User.objects.get(phone_number="+919811122233")
        self.assertTrue(user.is_phone_verified)

    def test_otp_expiry_and_max_attempts_lockout(self):
        send_resp = self.client.post(
            reverse("accounts:otp-send"),
            {
                "identifier": "+919800011122",
                "channel": OTPVerification.Channel.PHONE,
                "purpose": OTPVerification.Purpose.LOGIN,
            },
            format="json",
        )
        self.assertEqual(send_resp.status_code, status.HTTP_200_OK)

        # 5 wrong attempts should lock the OTP
        for _ in range(5):
            bad_resp = self.client.post(
                reverse("accounts:otp-verify"),
                {
                    "identifier": "+919800011122",
                    "purpose": OTPVerification.Purpose.LOGIN,
                    "otp_code": "000000",
                },
                format="json",
            )
            self.assertEqual(bad_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Even correct OTP is now rejected because max_attempts exhausted
        locked_resp = self.client.post(
            reverse("accounts:otp-verify"),
            {
                "identifier": "+919800011122",
                "purpose": OTPVerification.Purpose.LOGIN,
                "otp_code": send_resp.data["dev_otp"],
            },
            format="json",
        )
        self.assertEqual(locked_resp.status_code, status.HTTP_400_BAD_REQUEST)

        # Test expired OTP
        send_resp2 = self.client.post(
            reverse("accounts:otp-send"),
            {
                "identifier": "+919800011122",
                "channel": OTPVerification.Channel.PHONE,
                "purpose": OTPVerification.Purpose.LOGIN,
            },
            format="json",
        )
        OTPVerification.objects.filter(identifier="+919800011122", is_used=False).update(
            expires_at=timezone.now() - timedelta(minutes=1)
        )
        exp_resp = self.client.post(
            reverse("accounts:otp-verify"),
            {
                "identifier": "+919800011122",
                "purpose": OTPVerification.Purpose.LOGIN,
                "otp_code": send_resp2.data["dev_otp"],
            },
            format="json",
        )
        self.assertEqual(exp_resp.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("expired", exp_resp.data["detail"].lower())

    def test_login_logout_refresh_devices_history_and_account_deletion(self):
        # 1. Register user
        reg = self.client.post(
            reverse("accounts:register-email"),
            {
                "email": "vikram@example.com",
                "password": "VikramPassword!99",
                "full_name": "Vikram Singh",
                "dpdp_consent_given": True,
            },
            format="json",
        )
        self.assertEqual(reg.status_code, status.HTTP_201_CREATED)

        # 2. Failed logins trigger suspicious flag on subsequent login
        for _ in range(3):
            bad_login = self.client.post(
                reverse("accounts:login"),
                {"identifier": "vikram@example.com", "password": "WrongPassword1"},
                format="json",
            )
            self.assertEqual(bad_login.status_code, status.HTTP_401_UNAUTHORIZED)

        # 3. Successful login
        login_resp = self.client.post(
            reverse("accounts:login"),
            {"identifier": "vikram@example.com", "password": "VikramPassword!99"},
            format="json",
        )
        self.assertEqual(login_resp.status_code, status.HTTP_200_OK)
        access = login_resp.data["tokens"]["access"]
        refresh = login_resp.data["tokens"]["refresh"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {access}")

        # 4. Register two devices (multi-device management)
        d1 = self.client.post(
            reverse("accounts:device-register"),
            {
                "device_uuid": "android-pixel-8-001",
                "device_name": "Vikram's Pixel 8",
                "platform": "ANDROID",
                "manufacturer": "Google",
                "model": "Pixel 8",
                "os_version": "15",
                "app_version": "1.0.0",
                "fcm_token": "fcm-token-1",
            },
            format="json",
        )
        self.assertEqual(d1.status_code, status.HTTP_201_CREATED)

        d2 = self.client.post(
            reverse("accounts:device-register"),
            {
                "device_uuid": "android-samsung-s24-002",
                "device_name": "Vikram's Galaxy S24",
                "platform": "ANDROID",
                "manufacturer": "Samsung",
                "model": "SM-S921B",
                "os_version": "14",
                "app_version": "1.0.0",
            },
            format="json",
        )
        self.assertEqual(d2.status_code, status.HTTP_201_CREATED)

        devices_list = self.client.get(reverse("accounts:device-list"))
        self.assertEqual(devices_list.status_code, status.HTTP_200_OK)
        self.assertEqual(devices_list.data["count"], 2)

        # Delete second device
        del_dev = self.client.delete(
            reverse("accounts:device-delete", kwargs={"device_id": d2.data["id"]})
        )
        self.assertEqual(del_dev.status_code, status.HTTP_200_OK)
        self.assertEqual(RegisteredDevice.objects.count(), 1)

        # 5. Profile GET & PATCH
        prof = self.client.patch(
            reverse("accounts:profile"),
            {"full_name": "Vikram S.", "theme_preference": "DARK"},
            format="json",
        )
        self.assertEqual(prof.status_code, status.HTTP_200_OK)
        self.assertEqual(prof.data["profile"]["theme_preference"], "DARK")

        # 6. Login History check
        history = self.client.get(reverse("accounts:login-history"))
        self.assertEqual(history.status_code, status.HTTP_200_OK)
        self.assertEqual(history.data["count"], 4)
        self.assertTrue(
            LoginHistory.objects.filter(identifier_attempted="vikram@example.com", is_suspicious=True).exists()
        )

        # 7. Forgot & Reset Password
        forgot = self.client.post(
            reverse("accounts:password-forgot"),
            {"identifier": "vikram@example.com"},
            format="json",
        )
        self.assertEqual(forgot.status_code, status.HTTP_200_OK)
        reset = self.client.post(
            reverse("accounts:password-reset"),
            {
                "identifier": "vikram@example.com",
                "otp_code": forgot.data["dev_otp"],
                "new_password": "NewStrongPassword!2026",
            },
            format="json",
        )
        self.assertEqual(reset.status_code, status.HTTP_200_OK)

        # Re-login with new password
        relogin = self.client.post(
            reverse("accounts:login"),
            {"identifier": "vikram@example.com", "password": "NewStrongPassword!2026"},
            format="json",
        )
        self.assertEqual(relogin.status_code, status.HTTP_200_OK)
        new_access = relogin.data["tokens"]["access"]
        new_refresh = relogin.data["tokens"]["refresh"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {new_access}")

        # 8. Logout blacklists refresh token
        logout_resp = self.client.post(
            reverse("accounts:logout"),
            {"refresh": new_refresh, "device_uuid": "android-pixel-8-001"},
            format="json",
        )
        self.assertEqual(logout_resp.status_code, status.HTTP_200_OK)

        # Refreshing with blacklisted token fails
        refresh_fail = self.client.post(
            reverse("accounts:token-refresh"), {"refresh": new_refresh}, format="json"
        )
        self.assertEqual(refresh_fail.status_code, status.HTTP_401_UNAUTHORIZED)

        # 9. DPDP Account Deletion
        del_resp = self.client.post(
            reverse("accounts:account-delete"),
            {"confirm_deletion": True, "password": "NewStrongPassword!2026"},
            format="json",
        )
        self.assertEqual(del_resp.status_code, status.HTTP_200_OK)
        deleted_user = User.objects.get(id=reg.data["user"]["id"])
        self.assertTrue(deleted_user.is_deleted)
        self.assertFalse(deleted_user.is_active)
        self.assertIsNone(deleted_user.email)
