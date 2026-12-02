from rest_framework import serializers
from ..admin_identity import AdminUserSerializer


class AdminLoginSerializer(serializers.Serializer):
    """관리자 로그인 입력 검증 시리얼라이저입니다."""

    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, style={"input_type": "password"})

