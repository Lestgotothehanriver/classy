"""관리자 업무 알림의 중복 방지와 트랜잭션 테스트입니다."""
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.db import transaction
from django.test import TestCase

from .models import AdminDeviceToken, AdminNotification
from .notification_service import _send_push, notify_admins


class AdminNotificationServiceTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        has_user_name = any(field.name == "user_name" for field in user_model._meta.fields)
        def make_user(name, **values):
            return user_model.objects.create_user(
                username=name, password="Test123!",
                **({"user_name": name} if has_user_name else {}), **values,
            )
        self.admin = make_user("admin", is_superuser=True)
        make_user("disabled", is_superuser=True, is_active=False)
        make_user("member", is_superuser=False)

    @patch("config.apps.adminops.notification_service._send_push")
    def test_deduplicates_and_sends_only_after_commit(self, send_push):
        data = dict(kind="inquiry", event_key="inquiry-created:1", target_id=1,
                    title="새 문의", body="새 문의가 있습니다.")
        with self.captureOnCommitCallbacks(execute=True) as callbacks:
            notify_admins(**data)
            notify_admins(**data)
            send_push.assert_not_called()
        self.assertEqual(len(callbacks), 1)
        self.assertEqual(AdminNotification.objects.count(), 1)
        self.assertEqual(AdminNotification.objects.get().admin, self.admin)
        send_push.assert_called_once()

    @patch("config.apps.adminops.notification_service._send_push")
    def test_rollback_discards_notification_and_callback(self, send_push):
        with self.captureOnCommitCallbacks(execute=True):
            try:
                with transaction.atomic():
                    notify_admins(kind="inquiry", event_key="inquiry-created:2",
                                  target_id=2, title="새 문의", body="새 문의가 있습니다.")
                    raise ValueError("rollback")
            except ValueError:
                pass
        self.assertFalse(AdminNotification.objects.exists())
        send_push.assert_not_called()

    @patch("config.apps.adminops.notification_service.logger.exception")
    @patch("config.apps.adminops.notification_service._record_notifications", side_effect=RuntimeError("failure"))
    def test_notification_failure_does_not_interrupt_request(self, record, log):
        with transaction.atomic():
            notify_admins(kind="inquiry", event_key="inquiry-created:3",
                          target_id=3, title="새 문의", body="새 문의가 있습니다.")
        record.assert_called_once()
        log.assert_called_once()

    @patch("config.apps.adminops.notification_service.threading.Thread")
    def test_push_only_targets_the_recipient_admin_devices(self, thread):
        other = get_user_model().objects.create_user(
            username="otheradmin", password="Test123!", is_superuser=True,
            **({"user_name": "otheradmin"} if any(
                field.name == "user_name" for field in get_user_model()._meta.fields
            ) else {}),
        )
        AdminDeviceToken.objects.create(admin=self.admin, token="mine", platform="android")
        AdminDeviceToken.objects.create(admin=other, token="other", platform="ios")
        _send_push(self.admin.pk, 17, "제목", "내용")
        args = thread.call_args.kwargs["args"]
        self.assertEqual(args[1], [("mine", "android")])
        self.assertEqual(args[4]["notification_id"], "17")
        thread.return_value.start.assert_called_once()
