"""관리자별 업무 알림 기록과 단말 푸시 발송입니다."""
import logging
import threading

from django.contrib.auth import get_user_model
from django.db import transaction

from .models import AdminDeviceToken, AdminNotification

logger = logging.getLogger(__name__)


def _send_push(admin_id, notification_id, title, body):
    """관리자 전용 단말에만 푸시를 비동기로 보냅니다."""
    rows = list(AdminDeviceToken.objects.filter(
        admin_id=admin_id, admin__is_active=True, admin__is_superuser=True,
    ).values_list("token", "platform"))
    if not rows:
        return
    from config.apps.notification.fcm import _dispatch_fcm
    threading.Thread(
        target=_dispatch_fcm,
        args=(f"admin:{admin_id}", rows, title, body, {
            "type": "admin_notification",
            "notification_id": str(notification_id),
        }),
        daemon=True,
    ).start()


def notify_admins(*, kind, event_key, target_id, title, body):
    """활성 슈퍼관리자별 알림을 중복 없이 기록하고 커밋 후 발송합니다."""
    try:
        with transaction.atomic():
            _record_notifications(
                kind=kind, event_key=event_key, target_id=target_id,
                title=title, body=body,
            )
    except Exception:
        # 알림 오류가 사용자 업무 트랜잭션을 실패시키지 않도록 별도 저장점에서 복구합니다.
        logger.exception("관리자 알림 저장 실패 kind=%s event_key=%s", kind, event_key)


def _record_notifications(*, kind, event_key, target_id, title, body):
    """동일 이벤트의 관리자별 중복을 방지합니다."""
    administrators = get_user_model().objects.filter(is_active=True, is_superuser=True).values_list("id", flat=True)
    for admin_id in administrators.iterator():
        notification, created = AdminNotification.objects.get_or_create(
            admin_id=admin_id,
            event_key=event_key,
            defaults={"kind": kind, "target_id": target_id, "title": title, "body": body},
        )
        if created:
            transaction.on_commit(
                lambda admin_id=admin_id, notification_id=notification.id: _send_push(
                    admin_id, notification_id, title, body,
                ),
                robust=True,
            )
