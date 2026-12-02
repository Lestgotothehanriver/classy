"""관리자 앱에서 웹 세션을 위한 단기 일회용 코드 교환입니다."""
import hashlib
import os
import secrets
from datetime import timedelta

from django.db import transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import AdminWebHandoff
from .permissions import IsSuperAdmin

HANDOFF_TTL_SECONDS = 60


def _digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _response(data, response_status):
    response = Response(data, status=response_status)
    response["Cache-Control"] = "no-store"
    return response


class AdminWebHandoffIssueView(APIView):
    """인증된 관리자가 짧은 수명의 일회용 코드를 발급받습니다."""

    permission_classes = [IsSuperAdmin]

    def post(self, request):
        token_key = getattr(request.auth, "key", None)
        if not token_key:
            return _response({"error": "인증이 필요합니다."}, status.HTTP_401_UNAUTHORIZED)
        now = timezone.now()
        code = secrets.token_urlsafe(32)
        AdminWebHandoff.objects.filter(expires_at__lt=now - timedelta(days=1)).delete()
        AdminWebHandoff.objects.create(
            admin=request.user, code_hash=_digest(code), token_hash=_digest(token_key),
            expires_at=now + timedelta(seconds=HANDOFF_TTL_SECONDS),
        )
        return _response({"code": code, "expires_in": HANDOFF_TTL_SECONDS}, status.HTTP_201_CREATED)


class AdminWebHandoffExchangeView(APIView):
    """관리자 웹 서버만 일회용 코드를 인증 토큰으로 교환합니다."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        shared_secret = os.environ.get("ADMIN_WEB_HANDOFF_SECRET", "")
        supplied = request.headers.get("X-Admin-Handoff-Secret", "")
        if len(shared_secret) < 32:
            return _response({"error": "웹 로그인 설정이 필요합니다."}, status.HTTP_503_SERVICE_UNAVAILABLE)
        if not secrets.compare_digest(shared_secret.encode("utf-8"), supplied.encode("utf-8")):
            return _response({"error": "접근할 수 없습니다."}, status.HTTP_403_FORBIDDEN)
        code = request.data.get("code")
        if not isinstance(code, str) or not 32 <= len(code) <= 128 or not code.isascii():
            return _response({"error": "유효하지 않은 코드입니다."}, status.HTTP_400_BAD_REQUEST)
        now = timezone.now()
        with transaction.atomic():
            handoff = AdminWebHandoff.objects.select_for_update().select_related("admin").filter(
                code_hash=_digest(code), consumed_at__isnull=True, expires_at__gt=now,
                admin__is_active=True, admin__is_superuser=True,
            ).first()
            if handoff is None:
                return _response({"error": "만료되었거나 사용된 코드입니다."}, status.HTTP_400_BAD_REQUEST)
            token = Token.objects.filter(user=handoff.admin).first()
            if token is None or not secrets.compare_digest(_digest(token.key), handoff.token_hash):
                return _response({"error": "인증이 만료되었습니다."}, status.HTTP_401_UNAUTHORIZED)
            claimed = AdminWebHandoff.objects.filter(
                pk=handoff.pk, consumed_at__isnull=True, expires_at__gt=now,
            ).update(consumed_at=now)
            if not claimed:
                return _response({"error": "만료되었거나 사용된 코드입니다."}, status.HTTP_400_BAD_REQUEST)
            from .admin_identity import AdminUserSerializer
            return _response({"token": token.key, "user": AdminUserSerializer(handoff.admin).data}, status.HTTP_200_OK)
