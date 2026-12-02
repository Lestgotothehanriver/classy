"""관리자 인증 응답의 공통 사용자 정보입니다."""
from rest_framework import serializers


class AdminUserSerializer(serializers.Serializer):
    """브라우저와 앱에 전달하는 관리자 요약입니다."""

    id = serializers.IntegerField(read_only=True)
    email = serializers.EmailField(read_only=True)
    user_name = serializers.CharField(read_only=True)
    is_superuser = serializers.BooleanField(read_only=True)
