import base64
import hashlib
import logging

from cryptography.fernet import Fernet
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from config.apps.accounts.models import Subject
from config.apps.chat_app.models import ChatRoom
from config.apps.promotions.services import reserve_tutoring_benefit
from config.apps.block.utils import users_have_block_relation

from .models import (
    CommissionInvoice,
    StudentPaybackAccount,
    TutoringRegistration,
    TutoringResource,
    TutoringResourceFile,
    TutoringSubmission,
)


logger = logging.getLogger(__name__)


class RegistrationPermissionError(Exception):
    pass


class RegistrationLockedError(Exception):
    """성사 등록 완료 후 참가자가 제출값을 다시 바꾸려 할 때 발생한다."""

    pass


def _notify_after_commit(notification, *args):
    """Registers a tutoring notification after the surrounding transaction commits.

    Notification delivery must never change a successfully committed registration
    request into an error response. Delivery failures are therefore recorded and
    isolated from the database state transition.
    """

    def send_notification():
        try:
            notification(*args)
        except Exception:
            logger.exception(
                "Failed to deliver committed tutoring registration notification."
            )

    transaction.on_commit(send_notification)


def participant_role(chat_room, user):
    if chat_room.student.user_id == user.id:
        return TutoringSubmission.Role.STUDENT
    if chat_room.instructor.user_id == user.id:
        return TutoringSubmission.Role.INSTRUCTOR
    raise RegistrationPermissionError("해당 채팅방의 참여자만 이용할 수 있습니다.")


def get_chat_room_for_user(chat_room_id, user, lock=False):
    queryset = ChatRoom.objects.select_related(
        "student__user", "instructor__user"
    )
    if lock:
        queryset = queryset.select_for_update()
    room = queryset.filter(pk=chat_room_id).first()
    if room is None:
        return None, None
    role = participant_role(room, user)
    counterpart = (
        room.instructor.user
        if role == TutoringSubmission.Role.STUDENT
        else room.student.user
    )
    if users_have_block_relation(user, counterpart):
        raise RegistrationPermissionError("차단 관계인 사용자의 과외 등록에 접근할 수 없습니다.")
    return room, role


def _fernet():
    configured_key = getattr(settings, "TUTORING_ACCOUNT_ENCRYPTION_KEY", "")
    if configured_key:
        key = configured_key.encode()
    else:
        digest = hashlib.sha256(settings.SECRET_KEY.encode()).digest()
        key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_account_number(account_number):
    return _fernet().encrypt(account_number.encode()).decode()


def decrypt_account_number(encrypted_account_number):
    return _fernet().decrypt(encrypted_account_number.encode()).decode()


def _submission_comparison(registration):
    submissions = {
        submission.role: submission
        for submission in registration.submissions.all()
        if submission.is_finalized
    }
    student = submissions.get(TutoringSubmission.Role.STUDENT)
    instructor = submissions.get(TutoringSubmission.Role.INSTRUCTOR)
    if not student or not instructor:
        return student, instructor, []

    mismatched_fields = []
    if student.class_type != instructor.class_type:
        mismatched_fields.append("classType")
    if student.first_month_fee != instructor.first_month_fee:
        mismatched_fields.append("firstMonthFee")
    return student, instructor, mismatched_fields


def _compare_submissions(registration):
    student, instructor, mismatched_fields = _submission_comparison(registration)

    if not student or not instructor:
        registration.attribute_validation_status = (
            TutoringRegistration.AttributeValidationStatus.UNCHECKED
        )
        registration.confirmed_class_type = ""
        registration.confirmed_first_month_fee = None
        registration.terms_confirmed_at = None
        return student, instructor, []

    if mismatched_fields:
        registration.attribute_validation_status = (
            TutoringRegistration.AttributeValidationStatus.MISMATCHED
        )
        registration.confirmed_class_type = ""
        registration.confirmed_first_month_fee = None
        registration.terms_confirmed_at = None
    else:
        registration.attribute_validation_status = (
            TutoringRegistration.AttributeValidationStatus.MATCHED
        )
        registration.confirmed_class_type = instructor.class_type
        registration.confirmed_first_month_fee = instructor.first_month_fee
        registration.terms_confirmed_at = timezone.now()
    return student, instructor, mismatched_fields


def commission_rate_bps(class_type):
    if class_type == TutoringSubmission.ClassType.SHORT_TERM:
        return getattr(settings, "TUTORING_SHORT_TERM_COMMISSION_RATE_BPS", 700)
    return getattr(settings, "TUTORING_REGULAR_COMMISSION_RATE_BPS", 1500)


def class_type_label(class_type):
    if class_type == TutoringSubmission.ClassType.SHORT_TERM:
        return "단기 수업"
    return "장기 수업"


def refresh_contract_status(registration):
    student, instructor, _ = _submission_comparison(registration)
    invoice = registration.commission_invoices.filter(
        invoice_type=CommissionInvoice.InvoiceType.INITIAL
    ).first()

    if not student or not instructor:
        status_value = TutoringRegistration.ContractStatus.COLLECTING
    elif (
        registration.attribute_validation_status
        == TutoringRegistration.AttributeValidationStatus.MATCHED
        and invoice is not None
        and invoice.status == CommissionInvoice.Status.PAID
    ):
        status_value = TutoringRegistration.ContractStatus.ACTIVE
    else:
        status_value = TutoringRegistration.ContractStatus.REGISTERED

    if registration.contract_status != status_value:
        registration.contract_status = status_value
        registration.save(update_fields=["contract_status", "updated_at"])
    if status_value == TutoringRegistration.ContractStatus.ACTIVE:
        from .payback_services import ensure_payback_payout
        ensure_payback_payout(registration)
    return status_value


@transaction.atomic
def sync_linked_payment_state(resource, notify=True):
    """``fee_payment_status`` 변경을 연결 인보이스·계약 상태에 반영한다.

    Django Admin 액션과 관리자 API 서비스가 **공유 호출**하는 상태 동기화 로직이다.
    ``TutoringResource.fee_payment_status`` 에 맞춰 INITIAL ``CommissionInvoice`` 상태를
    갱신하고 ``refresh_contract_status`` 로 계약 상태를 재계산하며, 상태 전이 시 1회만
    양측/강사에게 알림을 보낸다.
    """
    from config.apps.notification.helpers import (
        notify_fee_payment_confirmed,
        notify_fee_payment_failed,
    )

    registration = getattr(resource, "registration", None)
    if registration is None:
        if notify and resource.fee_payment_status == "PAID":
            _notify_after_commit(notify_fee_payment_confirmed, resource)
        elif notify and resource.fee_payment_status == "FAILED":
            _notify_after_commit(notify_fee_payment_failed, resource)
        return

    previous_contract_status = registration.contract_status
    invoice = registration.commission_invoices.select_for_update().filter(
        invoice_type=CommissionInvoice.InvoiceType.INITIAL
    ).first()
    previous_invoice_status = invoice.status if invoice else None
    if invoice:
        if resource.fee_payment_status == "PAID":
            invoice.status = CommissionInvoice.Status.PAID
            invoice.paid_at = invoice.paid_at or timezone.now()
        elif resource.fee_payment_status == "FAILED":
            invoice.status = CommissionInvoice.Status.FAILED
            invoice.paid_at = None
        else:
            invoice.status = CommissionInvoice.Status.PAYMENT_PENDING
            invoice.paid_at = None
        invoice.save(update_fields=["status", "paid_at", "updated_at"])
        if (
            resource.fee_payment_status == "PAID"
            and previous_invoice_status != CommissionInvoice.Status.PAID
        ):
            from config.apps.promotions.services import (
                consume_confirmed_tutoring_benefit,
            )

            consume_confirmed_tutoring_benefit(invoice)

    contract_status = refresh_contract_status(registration)
    if (
        notify
        and contract_status == TutoringRegistration.ContractStatus.ACTIVE
        and previous_contract_status != TutoringRegistration.ContractStatus.ACTIVE
    ):
        _notify_after_commit(notify_fee_payment_confirmed, resource)
    elif (
        notify
        and resource.fee_payment_status == "FAILED"
        and previous_invoice_status != CommissionInvoice.Status.FAILED
    ):
        # FAILED 전환 시 1회만 발송 (invoice 상태 전환 edge-guard)
        _notify_after_commit(notify_fee_payment_failed, resource)


@transaction.atomic
def confirm_fee_payment(resource, *, notify=True):
    """수수료 입금을 확인 처리(→PAID)하고 연결 상태를 동기화한다."""
    resource.fee_payment_status = "PAID"
    resource.save(update_fields=["fee_payment_status"])
    sync_linked_payment_state(resource, notify=notify)
    return resource


@transaction.atomic
def mark_fee_payment_failed(resource, *, notify=True):
    """수수료 입금을 실패 처리(→FAILED)하고 연결 상태를 동기화한다."""
    resource.fee_payment_status = "FAILED"
    resource.save(update_fields=["fee_payment_status"])
    sync_linked_payment_state(resource, notify=notify)
    return resource


def _replace_proof_files(resource, proof_files):
    for stored_file in resource.files.all():
        stored_file.file.delete(save=False)
        stored_file.delete()
    for uploaded_file in proof_files:
        TutoringResourceFile.objects.create(
            tutoring_resource=resource,
            file=uploaded_file,
        )


def _is_registration_rejected(registration, resource):
    """수수료 상태와 독립적으로 성사 등록의 재제출 가능 여부를 판단한다."""
    return (
        registration.attribute_validation_status
        == TutoringRegistration.AttributeValidationStatus.MISMATCHED
        or (resource is not None and resource.fee_payment_status == "FAILED")
    )


def _reopen_rejected_registration(registration):
    """반려된 성사 등록을 양측 재제출 가능한 상태로 되돌린다."""
    resource = getattr(registration, "resource", None)
    if resource is None or not _is_registration_rejected(registration, resource):
        return

    _replace_proof_files(resource, ())
    resource.fee_payment_status = "PENDING"
    resource.save(update_fields=["fee_payment_status"])
    registration.submissions.update(is_finalized=False)
    registration.rejection_reason = ""
    registration.save(update_fields=["rejection_reason", "updated_at"])

    invoice = registration.commission_invoices.select_for_update().filter(
        invoice_type=CommissionInvoice.InvoiceType.INITIAL
    ).first()
    if invoice is not None:
        invoice.status = CommissionInvoice.Status.READY
        invoice.paid_at = None
        invoice.save(update_fields=["status", "paid_at", "updated_at"])

    from config.apps.adminops.models import AdminActionLog

    AdminActionLog.record(
        admin=None,
        action="tutoring_registration.reopen_after_rejection",
        target_type="TutoringRegistration",
        target_id=registration.pk,
        metadata={"resource_id": resource.pk, "proof_files_removed": True},
    )


def _auto_reject_mismatched_registration(registration, resource):
    """양측 최종 수업 조건 불일치를 즉시 반려 상태로 전환한다."""
    if (
        registration.attribute_validation_status
        != TutoringRegistration.AttributeValidationStatus.MISMATCHED
        or resource.fee_payment_status == "FAILED"
    ):
        return

    before = resource.fee_payment_status
    mark_fee_payment_failed(resource, notify=False)
    registration.rejection_reason = "양측이 입력한 수업 유형 또는 수업료가 일치하지 않아요. 다시 확인 후 성사 등록을 진행해 주세요."
    registration.save(update_fields=["rejection_reason", "updated_at"])

    from config.apps.adminops.models import AdminActionLog

    AdminActionLog.record(
        admin=None,
        action="tutoring_registration.auto_reject_mismatch",
        target_type="TutoringRegistration",
        target_id=registration.pk,
        reason=registration.rejection_reason,
        metadata={
            "before": before,
            "after": resource.fee_payment_status,
            "resource_id": resource.pk,
        },
    )


def _sync_resource(
    registration,
    room,
    student_submission,
    instructor_submission,
    subject_ids,
    proof_files,
):
    resource, _ = TutoringResource.objects.select_for_update().get_or_create(
        registration=registration,
        defaults={
            "student": room.student,
            "instructor": room.instructor,
        },
    )
    preferred_submission = instructor_submission or student_submission
    resource.student = room.student
    resource.instructor = room.instructor
    resource.start_date = registration.start_date
    resource.class_type = (
        class_type_label(preferred_submission.class_type)
        if preferred_submission
        else ""
    )
    resource.first_month_fee = (
        preferred_submission.first_month_fee if preferred_submission else None
    )
    resource.is_student_confirmed = student_submission is not None
    resource.is_instructor_confirmed = instructor_submission is not None
    resource.save()

    if subject_ids:
        resource.subject.set(Subject.objects.filter(number__in=subject_ids))

    if proof_files:
        _replace_proof_files(resource, proof_files)

    invoice = registration.commission_invoices.filter(
        invoice_type=CommissionInvoice.InvoiceType.INITIAL
    ).first()
    if invoice is None or invoice.status == CommissionInvoice.Status.READY:
        resource.fee_payment_status = "PENDING"
    elif invoice.status == CommissionInvoice.Status.PAID:
        resource.fee_payment_status = "PAID"
    elif invoice.status == CommissionInvoice.Status.FAILED:
        resource.fee_payment_status = "FAILED"
    else:
        resource.fee_payment_status = "AWAITING_CONFIRMATION"
    resource.save(update_fields=["fee_payment_status"])
    return resource


def save_my_registration(
    chat_room_id,
    user,
    validated_data,
    proof_files=(),
    prepare_payment=False,
):
    """현재 사용자의 독립 제출과 수동 입금 검증 정보를 원자적으로 저장한다."""
    with transaction.atomic():
        room, role = get_chat_room_for_user(chat_room_id, user, lock=True)
        if room is None:
            return None

        registration, _ = (
            TutoringRegistration.objects.select_for_update().get_or_create(
                chat_room=room,
                defaults={
                    "student": room.student.user,
                    "instructor": room.instructor.user,
                    "subject": validated_data["subject"],
                    "start_date": validated_data["start_date"],
                },
            )
        )
        if registration.contract_status == TutoringRegistration.ContractStatus.ACTIVE:
            raise RegistrationLockedError("성사 등록 완료 후에는 수정할 수 없습니다.")

        existing_submission = registration.submissions.filter(role=role).first()
        if existing_submission and existing_submission.is_finalized:
            resource = getattr(registration, "resource", None)
            if resource is None or not _is_registration_rejected(
                registration, resource
            ):
                raise RegistrationLockedError("제출한 성사 등록은 반려된 경우에만 수정할 수 있습니다.")
            _reopen_rejected_registration(registration)

        registration.subject = validated_data["subject"]
        registration.start_date = validated_data["start_date"]

        current_submission, _ = TutoringSubmission.objects.update_or_create(
            registration=registration,
            role=role,
            defaults={
                "submitted_by": user,
                "class_type": validated_data["class_type"],
                "first_month_fee": validated_data["first_month_fee"],
                "is_finalized": not prepare_payment,
            },
        )

        if role == TutoringSubmission.Role.STUDENT:
            account = validated_data["payback_account"]
            StudentPaybackAccount.objects.update_or_create(
                registration=registration,
                defaults={
                    "bank_code": account["bank_code"],
                    "encrypted_account_number": encrypt_account_number(
                        account["account_number"]
                    ),
                    "account_holder": account["account_holder"],
                    "verification_status": (
                        StudentPaybackAccount.VerificationStatus.UNVERIFIED
                    ),
                    "verified_at": None,
                },
            )

        registration.refresh_from_db()
        previous_validation_status = registration.attribute_validation_status
        student_submission, instructor_submission, mismatched_fields = (
            _compare_submissions(registration)
        )
        registration.save()

        if (
            registration.attribute_validation_status
            == TutoringRegistration.AttributeValidationStatus.MISMATCHED
            and previous_validation_status
            != TutoringRegistration.AttributeValidationStatus.MISMATCHED
        ):
            # MISMATCHED 전환 시 1회만 양측에 알림 (반복 제출 시 중복 방지)
            from config.apps.notification.helpers import (
                notify_registration_mismatched,
            )

            _notify_after_commit(notify_registration_mismatched, registration)

        invoice = None
        if role == TutoringSubmission.Role.INSTRUCTOR:
            invoice = registration.commission_invoices.filter(
                invoice_type=CommissionInvoice.InvoiceType.INITIAL
            ).first()
            promotion_benefit = None
            promotion_usage_number = None
            if invoice is None:
                promotion_benefit, promotion_usage_number = reserve_tutoring_benefit(
                    registration.instructor.instructor_profile
                )
            rate_bps = (
                promotion_benefit.tutoring_commission_rate_bps
                if promotion_benefit is not None
                else invoice.commission_rate_bps
                if invoice is not None and invoice.promotion_benefit_id is not None
                else commission_rate_bps(current_submission.class_type)
            )
            commission_amount = (
                current_submission.first_month_fee * rate_bps // 10000
            )
            if invoice is None:
                invoice = CommissionInvoice.objects.create(
                    registration=registration,
                    invoice_type=CommissionInvoice.InvoiceType.INITIAL,
                    base_amount=current_submission.first_month_fee,
                    commission_rate_bps=rate_bps,
                    commission_amount=commission_amount,
                    status=(
                        CommissionInvoice.Status.READY
                        if prepare_payment
                        else CommissionInvoice.Status.PAYMENT_PENDING
                    ),
                    paid_at=None,
                    promotion_benefit=promotion_benefit,
                    promotion_usage_number=promotion_usage_number,
                )
            else:
                invoice.base_amount = current_submission.first_month_fee
                invoice.commission_rate_bps = rate_bps
                invoice.commission_amount = commission_amount
                invoice.status = (
                    CommissionInvoice.Status.READY
                    if prepare_payment
                    else CommissionInvoice.Status.PAYMENT_PENDING
                )
                invoice.paid_at = None
                invoice.save(
                    update_fields=[
                        "base_amount",
                        "commission_rate_bps",
                        "commission_amount",
                        "status",
                        "paid_at",
                        "updated_at",
                    ]
                )

        if prepare_payment:
            return {
                "registration": registration,
                "resource": None,
                "invoice": invoice,
                "role": role,
                "mismatched_fields": mismatched_fields,
            }

        old_fee_status = TutoringResource.objects.filter(
            registration=registration,
        ).values_list("fee_payment_status", flat=True).first()
        resource = _sync_resource(
            registration,
            room,
            student_submission,
            instructor_submission,
            validated_data.get("subject_ids", []),
            proof_files,
        )
        _auto_reject_mismatched_registration(registration, resource)
        if old_fee_status != "AWAITING_CONFIRMATION" and resource.fee_payment_status == "AWAITING_CONFIRMATION":
            from config.apps.adminops.notification_service import notify_admins
            notify_admins(
                kind="tutoring",
                event_key=f"fee-confirmation:{registration.pk}:{current_submission.updated_at.isoformat()}",
                target_id=registration.pk, title="과외 수수료 입금 확인이 필요합니다",
                body="확인이 필요한 수수료 입금 증빙이 있습니다.",
            )
        if invoice is not None:
            invoice.refresh_from_db()
        previous_contract_status = registration.contract_status
        contract_status = refresh_contract_status(registration)
        if (
            contract_status == TutoringRegistration.ContractStatus.ACTIVE
            and previous_contract_status
            != TutoringRegistration.ContractStatus.ACTIVE
        ):
            from config.apps.notification.helpers import (
                notify_fee_payment_confirmed,
            )

            _notify_after_commit(notify_fee_payment_confirmed, resource)

        if invoice is None:
            invoice = registration.commission_invoices.filter(
                invoice_type=CommissionInvoice.InvoiceType.INITIAL
            ).first()

        return {
            "registration": registration,
            "resource": resource,
            "invoice": invoice,
            "role": role,
            "mismatched_fields": mismatched_fields,
        }


def serialize_payment(invoice):
    if invoice is None:
        return None
    return {
        "invoiceId": invoice.pk,
        "amount": invoice.commission_amount,
        "commissionRateBps": invoice.commission_rate_bps,
        "promotionApplied": invoice.promotion_benefit_id is not None,
        "promotionUsageNumber": invoice.promotion_usage_number,
        "status": invoice.status,
        "bank": settings.TUTORING_PAYMENT_BANK,
        "accountNumber": settings.TUTORING_PAYMENT_ACCOUNT_NUMBER,
        "paidAt": invoice.paid_at,
    }


def serialize_registration(registration, user, role=None, mismatched_fields=None):
    if role is None:
        role = (
            TutoringSubmission.Role.STUDENT
            if registration.student_id == user.id
            else TutoringSubmission.Role.INSTRUCTOR
        )
    submissions = {
        submission.role: submission
        for submission in registration.submissions.all()
    }
    mine = submissions.get(role)
    counterparty_role = (
        TutoringSubmission.Role.INSTRUCTOR
        if role == TutoringSubmission.Role.STUDENT
        else TutoringSubmission.Role.STUDENT
    )
    counterparty = submissions.get(counterparty_role)
    if mismatched_fields is None:
        _, _, mismatched_fields = _submission_comparison(registration)

    resource = getattr(registration, "resource", None)
    data = {
        "registrationId": registration.pk,
        "resourceId": resource.pk if resource else None,
        "chatRoomId": registration.chat_room_id,
        "subject": registration.subject,
        "startDate": registration.start_date,
        "student": {
            "id": registration.student_id,
            "userName": registration.student.user_name,
        },
        "instructor": {
            "id": registration.instructor_id,
            "userName": registration.instructor.user_name,
        },
        "attributeValidationStatus": registration.attribute_validation_status,
        "contractStatus": registration.contract_status,
        "studentSubmitted": bool(
            submissions.get(TutoringSubmission.Role.STUDENT)
            and submissions[TutoringSubmission.Role.STUDENT].is_finalized
        ),
        "instructorSubmitted": bool(
            submissions.get(TutoringSubmission.Role.INSTRUCTOR)
            and submissions[TutoringSubmission.Role.INSTRUCTOR].is_finalized
        ),
        "mySubmissionFinalized": mine.is_finalized if mine else False,
        "mySubmission": None,
        "counterpartySubmission": {
            "submitted": bool(counterparty and counterparty.is_finalized),
        },
    }
    if mine:
        data["mySubmission"] = {
            "role": mine.role,
            "classType": mine.class_type,
            "firstMonthFee": mine.first_month_fee,
            "submittedAt": mine.updated_at,
            "isFinalized": mine.is_finalized,
        }
    if (
        registration.attribute_validation_status
        == TutoringRegistration.AttributeValidationStatus.MISMATCHED
    ):
        data["mismatchedFields"] = mismatched_fields
    if role == TutoringSubmission.Role.STUDENT:
        try:
            payback_account = registration.student_payback_account
        except StudentPaybackAccount.DoesNotExist:
            payback_account = None
        if payback_account:
            # 계좌번호는 본인 학생의 재제출 폼에만 복호화해 전달한다.
            # 상대 강사와 일반 리소스 목록에는 절대 포함하지 않는다.
            data["myPaybackAccount"] = {
                "bankCode": payback_account.bank_code,
                "accountNumber": decrypt_account_number(
                    payback_account.encrypted_account_number
                ),
                "accountHolder": payback_account.account_holder,
            }
    return data
