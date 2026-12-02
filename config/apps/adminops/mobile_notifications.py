"""관리자 앱의 업무 알림 및 단말 등록 API입니다."""

from rest_framework import serializers, status
from rest_framework.generics import ListAPIView, get_object_or_404
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AdminDeviceToken, AdminNotification
from .permissions import IsSuperAdmin


class AdminNotificationSerializer(serializers.ModelSerializer):
    """관리자 본인에게 표시할 알림입니다."""

    destination = serializers.SerializerMethodField()

    def get_destination(self, notification):
        """열기 요청에서만 업무 유형에 맞는 관리자 웹 경로를 확인합니다."""
        if not self.context.get("resolve_destination"):
            return None
        if notification.kind == "report":
            from config.apps.report.models import Report
            user_id = Report.objects.filter(pk=notification.target_id).values_list("reported_user_id", flat=True).first()
            return f"/reports/{user_id}" if user_id else None
        from django.apps import apps
        targets = {
            "tutoring": ("tutoring", "TutoringRegistration", "/tutoring-registrations/"),
            "settlement": ("cash", "SettlementRecord", "/settlements/"),
            "verification": ("pending", "PendingInstructor", "/instructor-verifications/"),
            "inquiry": ("support", "SupportTicket", "/inquiries/"),
            "support_chat": ("support", "SupportConversation", "/support-conversations/"),
        }
        target = targets.get(notification.kind)
        if not target:
            return None
        app, model, prefix = target
        if not apps.get_model(app, model).objects.filter(pk=notification.target_id).exists():
            return None
        return f"{prefix}{notification.target_id}"

    class Meta:
        model = AdminNotification
        fields = ["id", "kind", "title", "body", "target_id", "is_read", "created_at", "destination"]
        read_only_fields = fields


class AdminNotificationPagination(PageNumberPagination):
    page_size = 20


class AdminNotificationListView(ListAPIView):
    """현재 관리자의 알림을 최신순으로 조회합니다."""

    permission_classes = [IsSuperAdmin]
    serializer_class = AdminNotificationSerializer
    pagination_class = AdminNotificationPagination

    def get_queryset(self):
        queryset = AdminNotification.objects.filter(admin=self.request.user)
        kind = self.request.query_params.get("kind")
        if kind:
            queryset = queryset.filter(kind=kind)
        return queryset


class AdminNotificationReadView(APIView):
    """현재 관리자의 알림을 읽음 처리합니다."""

    permission_classes = [IsSuperAdmin]

    def post(self, request, pk):
        notification = get_object_or_404(AdminNotification, pk=pk, admin=request.user)
        if not notification.is_read:
            notification.is_read = True
            notification.save(update_fields=["is_read"])
        return Response(AdminNotificationSerializer(notification, context={"resolve_destination": True}).data)


class DeviceTokenSerializer(serializers.Serializer):
    token = serializers.CharField(max_length=500, trim_whitespace=True)
    platform = serializers.ChoiceField(choices=["android", "ios"])


class AdminDeviceTokenView(APIView):
    """관리자 앱의 FCM 토큰을 등록하거나 현재 단말을 해제합니다."""

    permission_classes = [IsSuperAdmin]

    def post(self, request):
        serializer = DeviceTokenSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        values = serializer.validated_data
        AdminDeviceToken.objects.update_or_create(
            token=values["token"],
            defaults={"admin": request.user, "platform": values["platform"]},
        )
        return Response(status=status.HTTP_204_NO_CONTENT)

    def delete(self, request):
        token = request.data.get("token")
        if not isinstance(token, str) or not token.strip():
            return Response({"error": "토큰이 필요합니다."}, status=status.HTTP_400_BAD_REQUEST)
        AdminDeviceToken.objects.filter(admin=request.user, token=token.strip()).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
