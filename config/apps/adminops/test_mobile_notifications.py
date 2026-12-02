"""관리자 알림과 단말 API 권한 및 상태 테스트입니다."""
from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase

from .models import AdminDeviceToken, AdminNotification


class AdminMobileNotificationTests(APITestCase):
    list_url = "/admin-api/v1/mobile/notifications/"
    device_url = "/admin-api/v1/mobile/device-token/"

    def setUp(self):
        user_model = get_user_model()
        has_user_name = any(field.name == "user_name" for field in user_model._meta.fields)

        def user(name, superuser):
            extra = {"user_name": name} if has_user_name else {}
            return user_model.objects.create_user(
                username=name, email=f"{name}@example.com", password="Test123!",
                is_superuser=superuser, **extra,
            )

        self.admin = user("admin", True)
        self.other = user("other", True)
        self.member = user("member", False)
        self.notification = AdminNotification.objects.create(
            admin=self.admin, kind="report", title="신고", event_key="report:1", target_id=1,
        )
        AdminNotification.objects.create(
            admin=self.other, kind="settlement", title="정산", event_key="settlement:1", target_id=1,
        )

    def test_admin_only_and_per_user_read(self):
        self.client.force_authenticate(user=self.member)
        self.assertEqual(self.client.get(self.list_url).status_code, 403)
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(self.list_url).data["count"], 1)
        url = f"{self.list_url}{self.notification.pk}/read/"
        self.assertEqual(self.client.post(url).status_code, 404)
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.get(self.list_url, {"kind": "settlement"}).data["count"], 0)
        self.assertEqual(self.client.post(url).status_code, 200)
        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_read)
        self.assertEqual(self.client.post(url).status_code, 200)

    def test_report_destination_uses_reported_user_and_missing_target_is_safe(self):
        from config.apps.report.models import Report

        report = Report.objects.create(reporter=self.admin, reported_user=self.member)
        self.notification.target_id = report.pk
        self.notification.save(update_fields=["target_id"])
        self.client.force_authenticate(user=self.admin)
        url = f"{self.list_url}{self.notification.pk}/read/"
        response = self.client.post(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["destination"], f"/reports/{self.member.pk}")
        report.delete()
        self.assertIsNone(self.client.post(url).data["destination"])

    def test_token_registration_transfer_and_scoped_delete(self):
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.post(self.device_url, {"token": "abc", "platform": "android"}, format="json").status_code, 204)
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.delete(self.device_url, {"token": "abc"}, format="json").status_code, 204)
        self.assertTrue(AdminDeviceToken.objects.filter(admin=self.admin, token="abc").exists())
        self.assertEqual(self.client.post(self.device_url, {"token": "abc", "platform": "ios"}, format="json").status_code, 204)
        self.assertTrue(AdminDeviceToken.objects.filter(admin=self.other, token="abc", platform="ios").exists())
        self.assertEqual(self.client.delete(self.device_url, {"token": "abc"}, format="json").status_code, 204)
        self.assertFalse(AdminDeviceToken.objects.filter(token="abc").exists())
