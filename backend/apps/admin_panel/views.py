from django.db.models import Count, Q, Sum
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import generics, permissions, serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import LoginHistory, User
from apps.accounts.serializers import LoginHistorySerializer, UserSerializer
from apps.accounts.services import blacklist_all_user_tokens, get_client_ip
from apps.connections.models import ConnectionCode, SupportSession
from apps.connections.serializers import SupportSessionSerializer
from apps.connections.services import disconnect_session
import re
from apps.subscriptions.models import Payment, PaymentGatewayConfig, Subscription
from .models import AbuseReport, AdminAuditLog, ExternalAPIConfig
from .permissions import IsAdminOrSupportStaff


class AdminAuditLogSerializer(serializers.ModelSerializer):
    admin_email = serializers.EmailField(source="admin_user.email", read_only=True, default=None)

    class Meta:
        model = AdminAuditLog
        fields = ["id", "admin_email", "action", "target_type", "target_id", "reason", "metadata", "ip_address", "created_at"]


class AbuseReportSerializer(serializers.ModelSerializer):
    class Meta:
        model = AbuseReport
        fields = [
            "id",
            "reporter",
            "reported_user",
            "session",
            "category",
            "description",
            "status",
            "resolution_notes",
            "created_at",
            "resolved_at",
        ]
        read_only_fields = ["id", "reporter", "status", "resolution_notes", "created_at", "resolved_at"]


class AdminOverviewView(APIView):
    permission_classes = [IsAdminOrSupportStaff]

    def get(self, request):
        total_users = User.objects.filter(is_deleted=False).count()
        active_users = User.objects.filter(is_deleted=False, is_active=True, is_blocked=False).count()
        total_sessions = SupportSession.objects.count()
        active_connections = SupportSession.objects.filter(
            status__in=[SupportSession.Status.ACCEPTED, SupportSession.Status.ACTIVE, SupportSession.Status.PAUSED]
        ).count()
        pending_requests = SupportSession.objects.filter(status=SupportSession.Status.PENDING).count()

        sub_breakdown = list(
            Subscription.objects.filter(status=Subscription.Status.ACTIVE)
            .values("plan__tier")
            .annotate(count=Count("id"))
        )
        total_revenue_inr = (
            Payment.objects.filter(status=Payment.Status.CAPTURED, verified_server_side=True)
            .aggregate(total=Sum("amount_inr"))["total"]
            or 0
        )

        return Response(
            {
                "total_users": total_users,
                "active_users": active_users,
                "total_sessions": total_sessions,
                "active_connections": active_connections,
                "pending_requests": pending_requests,
                "subscription_breakdown": sub_breakdown,
                "total_revenue_inr": str(total_revenue_inr),
            },
            status=status.HTTP_200_OK,
        )


class AdminUserListView(generics.ListAPIView):
    permission_classes = [IsAdminOrSupportStaff]
    serializer_class = UserSerializer

    def get_queryset(self):
        qs = User.objects.filter(is_deleted=False).select_related("profile")
        q = self.request.query_params.get("q", "").strip()
        if q:
            qs = qs.filter(
                Q(email__icontains=q) | Q(phone_number__icontains=q) | Q(profile__full_name__icontains=q)
            )
        return qs


class AdminBlockUserView(APIView):
    permission_classes = [IsAdminOrSupportStaff]

    def post(self, request, user_id):
        target = get_object_or_404(User, id=user_id, is_deleted=False)
        action = request.data.get("action", "BLOCK").upper()
        reason = request.data.get("reason", "").strip()
        if not reason:
            return Response({"reason": ["Audit reason is required."]}, status=status.HTTP_400_BAD_REQUEST)

        if action == "BLOCK":
            target.is_blocked = True
            target.blocked_reason = reason
            target.save(update_fields=["is_blocked", "blocked_reason", "updated_at"])
            blacklist_all_user_tokens(target)
        elif action == "UNBLOCK":
            target.is_blocked = False
            target.blocked_reason = ""
            target.save(update_fields=["is_blocked", "blocked_reason", "updated_at"])
        else:
            return Response({"detail": "Invalid action. Use BLOCK or UNBLOCK."}, status=status.HTTP_400_BAD_REQUEST)

        AdminAuditLog.objects.create(
            admin_user=request.user,
            action=f"USER_{action}",
            target_type="User",
            target_id=str(target.id),
            reason=reason,
            ip_address=get_client_ip(request),
        )
        return Response(UserSerializer(target).data, status=status.HTTP_200_OK)


class AdminSessionListView(generics.ListAPIView):
    permission_classes = [IsAdminOrSupportStaff]
    serializer_class = SupportSessionSerializer
    queryset = SupportSession.objects.all()


class AdminTerminateSessionView(APIView):
    permission_classes = [IsAdminOrSupportStaff]

    def post(self, request, session_id):
        session = get_object_or_404(SupportSession, id=session_id)
        reason = request.data.get("reason", "Terminated by administrator for policy violation").strip()
        ok, msg = disconnect_session(session=session, actor=request.user, reason=reason, force_terminate=True)
        if not ok:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        AdminAuditLog.objects.create(
            admin_user=request.user,
            action="SESSION_TERMINATE",
            target_type="SupportSession",
            target_id=str(session.id),
            reason=reason,
            ip_address=get_client_ip(request),
        )
        return Response({"message": msg, "session": SupportSessionSerializer(session).data}, status=status.HTTP_200_OK)


class AdminSecurityLogsView(APIView):
    permission_classes = [IsAdminOrSupportStaff]

    def get(self, request):
        suspicious_logins = LoginHistory.objects.filter(is_suspicious=True)[:50]
        audit_logs = AdminAuditLog.objects.all()[:50]
        abuse_reports = AbuseReport.objects.all()[:50]
        return Response(
            {
                "suspicious_logins": LoginHistorySerializer(suspicious_logins, many=True).data,
                "audit_logs": AdminAuditLogSerializer(audit_logs, many=True).data,
                "abuse_reports": AbuseReportSerializer(abuse_reports, many=True).data,
            },
            status=status.HTTP_200_OK,
        )


class AbuseReportCreateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        serializer = AbuseReportSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        report = serializer.save(reporter=request.user)
        return Response(AbuseReportSerializer(report).data, status=status.HTTP_201_CREATED)


def _mask_secret(val: str) -> str:
    if not val:
        return ""
    if len(val) <= 6:
        return "******"
    return f"{val[:4]}****{val[-4:]}"


class AdminPaymentConfigView(APIView):
    permission_classes = [IsAdminOrSupportStaff]

    def _serialize(self, cfg: PaymentGatewayConfig) -> dict:
        return {
            "razorpay_key_id": cfg.razorpay_key_id,
            "razorpay_key_secret_masked": _mask_secret(cfg.razorpay_key_secret),
            "has_key_secret": bool(cfg.razorpay_key_secret),
            "razorpay_webhook_secret_masked": _mask_secret(cfg.razorpay_webhook_secret),
            "has_webhook_secret": bool(cfg.razorpay_webhook_secret),
            "merchant_upi_id": cfg.merchant_upi_id,
            "merchant_display_name": cfg.merchant_display_name,
            "is_live_mode": cfg.is_live_mode,
            "updated_at": cfg.updated_at,
        }

    def get(self, request):
        cfg = PaymentGatewayConfig.get_active()
        return Response(self._serialize(cfg), status=status.HTTP_200_OK)

    def put(self, request):
        return self._update(request)

    def patch(self, request):
        return self._update(request)

    def _update(self, request):
        cfg = PaymentGatewayConfig.get_active()
        upi_id = request.data.get("merchant_upi_id")
        if upi_id is not None:
            upi_clean = upi_id.strip()
            if upi_clean and not re.match(r"^[\w.\-]{2,}@[a-zA-Z]{2,}$", upi_clean):
                return Response(
                    {"merchant_upi_id": ["Enter a valid UPI ID (e.g. remotebhi@okaxis)."]},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            cfg.merchant_upi_id = upi_clean

        if "razorpay_key_id" in request.data:
            cfg.razorpay_key_id = str(request.data["razorpay_key_id"]).strip()
        if request.data.get("razorpay_key_secret"):
            cfg.razorpay_key_secret = str(request.data["razorpay_key_secret"]).strip()
        if request.data.get("razorpay_webhook_secret"):
            cfg.razorpay_webhook_secret = str(request.data["razorpay_webhook_secret"]).strip()
        if "merchant_display_name" in request.data:
            cfg.merchant_display_name = str(request.data["merchant_display_name"]).strip() or "Remote Bhi"
        if "is_live_mode" in request.data:
            cfg.is_live_mode = bool(request.data["is_live_mode"])

        cfg.save()
        AdminAuditLog.objects.create(
            admin_user=request.user,
            action="PAYMENT_CONFIG_UPDATED",
            target_type="PaymentGatewayConfig",
            target_id=str(cfg.id),
            reason="Updated Razorpay / UPI merchant settings",
            metadata={"razorpay_key_id": cfg.razorpay_key_id, "merchant_upi_id": cfg.merchant_upi_id, "is_live_mode": cfg.is_live_mode},
            ip_address=get_client_ip(request),
        )
        return Response(self._serialize(cfg), status=status.HTTP_200_OK)


class AdminSubscriptionsView(APIView):
    permission_classes = [IsAdminOrSupportStaff]

    def get(self, request):
        subs = Subscription.objects.select_related("user", "plan").order_by("-created_at")[:50]
        payments = Payment.objects.select_related("user").order_by("-created_at")[:50]
        return Response(
            {
                "subscriptions": [
                    {
                        "id": str(s.id),
                        "user_identifier": s.user.email or s.user.phone_number,
                        "plan_name": s.plan.name,
                        "tier": s.plan.tier,
                        "status": s.status,
                        "expires_at": s.expires_at,
                    }
                    for s in subs
                ],
                "payments": [
                    {
                        "id": str(p.id),
                        "user_identifier": p.user.email or p.user.phone_number,
                        "amount_inr": str(p.amount_inr),
                        "payment_method": p.payment_method,
                        "status": p.status,
                        "invoice_number": p.invoice_number,
                        "created_at": p.created_at,
                    }
                    for p in payments
                ],
            },
            status=status.HTTP_200_OK,
        )


class AdminIntegrationsConfigView(APIView):
    """Manage all external API keys (SMS, SMTP, FCM, STUN/TURN, Antivirus) from Admin Dashboard."""

    permission_classes = [IsAdminOrSupportStaff]

    def _serialize(self, cfg: ExternalAPIConfig) -> dict:
        return {
            "sms_provider": cfg.sms_provider,
            "sms_api_key_masked": _mask_secret(cfg.sms_api_key),
            "has_sms_api_key": bool(cfg.sms_api_key),
            "sms_sender_id": cfg.sms_sender_id,
            "sms_template_id": cfg.sms_template_id,
            "smtp_host": cfg.smtp_host,
            "smtp_port": cfg.smtp_port,
            "smtp_username": cfg.smtp_username,
            "smtp_password_masked": _mask_secret(cfg.smtp_password),
            "has_smtp_password": bool(cfg.smtp_password),
            "smtp_from_email": cfg.smtp_from_email,
            "fcm_project_id": cfg.fcm_project_id,
            "fcm_server_key_masked": _mask_secret(cfg.fcm_server_key),
            "has_fcm_server_key": bool(cfg.fcm_server_key),
            "stun_url": cfg.stun_url,
            "turn_url": cfg.turn_url,
            "turn_secret_masked": _mask_secret(cfg.turn_secret),
            "has_turn_secret": bool(cfg.turn_secret),
            "malware_scan_provider": cfg.malware_scan_provider,
            "malware_scan_api_key_masked": _mask_secret(cfg.malware_scan_api_key),
            "has_malware_scan_api_key": bool(cfg.malware_scan_api_key),
            "updated_at": cfg.updated_at,
        }

    def get(self, request):
        return Response(self._serialize(ExternalAPIConfig.get_active()), status=status.HTTP_200_OK)

    def put(self, request):
        return self._update(request)

    def patch(self, request):
        return self._update(request)

    def _update(self, request):
        cfg = ExternalAPIConfig.get_active()
        plain_fields = [
            "sms_provider",
            "sms_sender_id",
            "sms_template_id",
            "smtp_host",
            "smtp_username",
            "smtp_from_email",
            "fcm_project_id",
            "stun_url",
            "turn_url",
            "malware_scan_provider",
        ]
        for field in plain_fields:
            if field in request.data:
                setattr(cfg, field, str(request.data[field]).strip())

        if "smtp_port" in request.data and request.data["smtp_port"]:
            cfg.smtp_port = int(request.data["smtp_port"])

        secret_fields = [
            "sms_api_key",
            "smtp_password",
            "fcm_server_key",
            "turn_secret",
            "malware_scan_api_key",
        ]
        for sfield in secret_fields:
            if request.data.get(sfield):
                setattr(cfg, sfield, str(request.data[sfield]).strip())

        cfg.save()
        AdminAuditLog.objects.create(
            admin_user=request.user,
            action="INTEGRATIONS_CONFIG_UPDATED",
            target_type="ExternalAPIConfig",
            target_id=str(cfg.id),
            reason="Updated external API credentials from Admin Dashboard",
            ip_address=get_client_ip(request),
        )
        return Response(self._serialize(cfg), status=status.HTTP_200_OK)


class AdminActiveCodesView(APIView):
    """Lists all active, unexpired 6-digit connection codes across all users for the Admin Dashboard."""

    permission_classes = [IsAdminOrSupportStaff]

    def get(self, request):
        now = timezone.now()
        ConnectionCode.objects.filter(
            status=ConnectionCode.Status.ACTIVE, expires_at__lte=now
        ).update(status=ConnectionCode.Status.EXPIRED)

        codes = (
            ConnectionCode.objects.filter(status=ConnectionCode.Status.ACTIVE, expires_at__gt=now)
            .select_related("owner", "device")
            .order_by("-created_at")
        )
        data = [
            {
                "id": str(c.id),
                "code": c.code,
                "owner_identifier": c.owner.email or c.owner.phone_number,
                "device_name": c.device.device_name,
                "platform": c.device.platform,
                "expires_at": c.expires_at,
                "seconds_remaining": max(0, int((c.expires_at - now).total_seconds())),
            }
            for c in codes
        ]
        return Response({"active_codes": data}, status=status.HTTP_200_OK)
