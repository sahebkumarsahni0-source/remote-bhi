from django.conf import settings
from django.db.models import Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema
from rest_framework import generics, permissions, status
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import RegisteredDevice, User
from apps.accounts.services import get_client_ip
from apps.subscriptions.services import check_connection_allowance
from .models import ConnectionCode, ConsentRecord, SupportSession
from .serializers import (
    ConnectionCodeGenerateSerializer,
    ConnectionCodeSerializer,
    ConnectionRequestSerializer,
    ConsentRecordSerializer,
    SessionConsentSerializer,
    SessionDisconnectSerializer,
    SessionRespondSerializer,
    SessionStateSerializer,
    SupportSessionSerializer,
)
from .services import (
    disconnect_session,
    generate_connection_code,
    request_connection_with_code,
    respond_to_session,
)


class GenerateConnectionCodeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=ConnectionCodeGenerateSerializer, responses={201: ConnectionCodeSerializer})
    def post(self, request):
        serializer = ConnectionCodeGenerateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        device = get_object_or_404(
            RegisteredDevice,
            id=serializer.validated_data["device_id"],
            user=request.user,
            is_active=True,
        )
        conn_code = generate_connection_code(request.user, device)
        return Response(ConnectionCodeSerializer(conn_code).data, status=status.HTTP_201_CREATED)


class ActiveConnectionCodeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(responses={200: ConnectionCodeSerializer(many=True)})
    def get(self, request):
        now = timezone.now()
        # Expire stale active codes lazily
        ConnectionCode.objects.filter(
            status=ConnectionCode.Status.ACTIVE, expires_at__lte=now
        ).update(status=ConnectionCode.Status.EXPIRED)

        if request.user.role in (User.Role.SUPPORT_AGENT, User.Role.ADMIN, User.Role.SUPER_ADMIN):
            qs = ConnectionCode.objects.filter(status=ConnectionCode.Status.ACTIVE, expires_at__gt=now)
        else:
            qs = ConnectionCode.objects.filter(
                owner=request.user, status=ConnectionCode.Status.ACTIVE, expires_at__gt=now
            )
        return Response(ConnectionCodeSerializer(qs, many=True).data, status=status.HTTP_200_OK)


class RevokeConnectionCodeView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        updated = ConnectionCode.objects.filter(
            owner=request.user, status=ConnectionCode.Status.ACTIVE
        ).update(status=ConnectionCode.Status.REVOKED)
        return Response({"revoked_count": updated}, status=status.HTTP_200_OK)


class RequestConnectionView(APIView):
    permission_classes = [permissions.IsAuthenticated]
    throttle_scope = "connection_request"

    @extend_schema(request=ConnectionRequestSerializer, responses={201: SupportSessionSerializer})
    def post(self, request):
        can_connect, reason, _ = check_connection_allowance(request.user)
        if not can_connect:
            return Response(
                {"detail": reason, "code": "subscription_required"},
                status=status.HTTP_402_PAYMENT_REQUIRED,
            )

        serializer = ConnectionRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        helper_device = None
        helper_device_id = serializer.validated_data.get("helper_device_id")
        if helper_device_id:
            helper_device = get_object_or_404(
                RegisteredDevice, id=helper_device_id, user=request.user, is_active=True
            )

        session, msg = request_connection_with_code(
            code_str=serializer.validated_data["code"],
            helper_user=request.user,
            helper_device=helper_device,
            resolution_quality=serializer.validated_data["resolution_quality"],
        )
        if not session:
            return Response({"detail": msg}, status=status.HTTP_400_BAD_REQUEST)

        return Response(
            {"message": msg, "session": SupportSessionSerializer(session).data},
            status=status.HTTP_201_CREATED,
        )


class PendingRequestsView(generics.ListAPIView):
    pagination_class = None
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SupportSessionSerializer

    def get_queryset(self):
        return SupportSession.objects.filter(
            host_user=self.request.user, status=SupportSession.Status.PENDING
        )


class SessionRespondView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=SessionRespondSerializer, responses={200: SupportSessionSerializer})
    def post(self, request, session_id):
        session = get_object_or_404(SupportSession, id=session_id)
        serializer = SessionRespondSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ok, msg = respond_to_session(
            session=session,
            owner=request.user,
            action=serializer.validated_data["action"],
            screen_share_consent_given=serializer.validated_data["screen_share_consent_given"],
            request=request,
        )
        if not ok:
            code = status.HTTP_403_FORBIDDEN if "owner" in msg.lower() else status.HTTP_400_BAD_REQUEST
            return Response({"detail": msg}, status=code)

        return Response(
            {"message": msg, "session": SupportSessionSerializer(session).data},
            status=status.HTTP_200_OK,
        )


class SessionConsentView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=SessionConsentSerializer, responses={201: ConsentRecordSerializer})
    def post(self, request, session_id):
        session = get_object_or_404(SupportSession, id=session_id, host_user=request.user)
        serializer = SessionConsentSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        consent = ConsentRecord.objects.create(
            user=request.user,
            session=session,
            consent_type=serializer.validated_data["consent_type"],
            granted=serializer.validated_data["granted"],
            policy_version=getattr(settings, "CURRENT_PRIVACY_POLICY_VERSION", "2026.1"),
            ip_address=get_client_ip(request),
            device_info=session.host_device.device_name,
        )
        return Response(ConsentRecordSerializer(consent).data, status=status.HTTP_201_CREATED)


class SessionStateView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=SessionStateSerializer, responses={200: SupportSessionSerializer})
    def post(self, request, session_id):
        session = get_object_or_404(SupportSession, id=session_id)
        if request.user.id not in (session.host_user_id, session.helper_user_id):
            return Response({"detail": "Not authorized for this session."}, status=status.HTTP_403_FORBIDDEN)

        serializer = SessionStateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        action = serializer.validated_data["action"]

        if action == "START":
            if session.status != SupportSession.Status.ACCEPTED:
                return Response({"detail": "Session must be ACCEPTED before starting."}, status=status.HTTP_400_BAD_REQUEST)
            session.status = SupportSession.Status.ACTIVE
        elif action == "PAUSE":
            if session.status != SupportSession.Status.ACTIVE:
                return Response({"detail": "Only ACTIVE sessions can be paused."}, status=status.HTTP_400_BAD_REQUEST)
            session.status = SupportSession.Status.PAUSED
        elif action == "RESUME":
            if session.status != SupportSession.Status.PAUSED:
                return Response({"detail": "Only PAUSED sessions can be resumed."}, status=status.HTTP_400_BAD_REQUEST)
            session.status = SupportSession.Status.ACTIVE
        elif action == "SET_QUALITY":
            quality = serializer.validated_data.get("resolution_quality")
            if not quality:
                return Response({"resolution_quality": ["Required for SET_QUALITY."]}, status=status.HTTP_400_BAD_REQUEST)
            session.resolution_quality = quality

        session.save()
        return Response(SupportSessionSerializer(session).data, status=status.HTTP_200_OK)


class SessionDisconnectView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    @extend_schema(request=SessionDisconnectSerializer)
    def post(self, request, session_id):
        session = get_object_or_404(SupportSession, id=session_id)
        serializer = SessionDisconnectSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        ok, msg = disconnect_session(
            session=session,
            actor=request.user,
            reason=serializer.validated_data["reason"],
        )
        if not ok:
            code = status.HTTP_403_FORBIDDEN if "authorized" in msg.lower() else status.HTTP_400_BAD_REQUEST
            return Response({"detail": msg}, status=code)

        return Response(
            {"message": msg, "session": SupportSessionSerializer(session).data},
            status=status.HTTP_200_OK,
        )


class SessionHistoryListView(generics.ListAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SupportSessionSerializer

    def get_queryset(self):
        return SupportSession.objects.filter(
            Q(host_user=self.request.user) | Q(helper_user=self.request.user)
        )


class SessionDetailView(generics.RetrieveAPIView):
    permission_classes = [permissions.IsAuthenticated]
    serializer_class = SupportSessionSerializer
    lookup_url_kwarg = "session_id"

    def get_queryset(self):
        return SupportSession.objects.filter(
            Q(host_user=self.request.user) | Q(helper_user=self.request.user)
        )
