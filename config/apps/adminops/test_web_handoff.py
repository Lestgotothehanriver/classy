"""관리자 웹 세션 교환의 권한과 일회성 테스트입니다."""
import os
from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.authtoken.models import Token
from rest_framework.test import APIRequestFactory, force_authenticate

from .models import AdminWebHandoff
from .web_handoff import AdminWebHandoffExchangeView, AdminWebHandoffIssueView


@patch.dict(os.environ, {"ADMIN_WEB_HANDOFF_SECRET": "a" * 48})
class AdminWebHandoffTests(TestCase):
    def setUp(self):
        model = get_user_model()
        extra = {"user_name": "admin"} if any(f.name == "user_name" for f in model._meta.fields) else {}
        self.admin = model.objects.create_user(username="admin", password="Test123!", is_superuser=True, **extra)
        self.token = Token.objects.create(user=self.admin)
        self.factory = APIRequestFactory()

    def issue(self):
        request = self.factory.post("/issue/", {}, format="json")
        force_authenticate(request, user=self.admin, token=self.token)
        return AdminWebHandoffIssueView.as_view()(request)

    def exchange(self, code, secret="a" * 48):
        request = self.factory.post("/exchange/", {"code": code}, format="json", HTTP_X_ADMIN_HANDOFF_SECRET=secret)
        return AdminWebHandoffExchangeView.as_view()(request)

    def test_success_once_and_secret_required(self):
        response = self.issue()
        self.assertEqual(response.status_code, 201)
        code = response.data["code"]
        self.assertFalse(AdminWebHandoff.objects.filter(code_hash=code).exists())
        self.assertEqual(self.exchange(code, "wrong").status_code, 403)
        exchanged = self.exchange(code)
        self.assertEqual(exchanged.status_code, 200)
        self.assertEqual(exchanged.data["token"], self.token.key)
        self.assertEqual(self.exchange(code).status_code, 400)

    def test_expired_and_revoked_tokens_are_rejected(self):
        code = self.issue().data["code"]
        AdminWebHandoff.objects.update(expires_at=timezone.now() - timedelta(seconds=1))
        self.assertEqual(self.exchange(code).status_code, 400)
        code = self.issue().data["code"]
        self.token.delete()
        self.assertEqual(self.exchange(code).status_code, 401)

    def test_disabled_superuser_cannot_exchange(self):
        code = self.issue().data["code"]
        self.admin.is_active = False
        self.admin.save(update_fields=["is_active"])
        self.assertEqual(self.exchange(code).status_code, 400)

    def test_non_superuser_cannot_issue(self):
        self.admin.is_superuser = False
        self.admin.save(update_fields=["is_superuser"])
        self.assertEqual(self.issue().status_code, 403)

    def test_missing_server_secret_fails_closed(self):
        code = self.issue().data["code"]
        with patch.dict(os.environ, {"ADMIN_WEB_HANDOFF_SECRET": ""}):
            self.assertEqual(self.exchange(code).status_code, 503)
