from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase
User = get_user_model()


class UserProfileEditPrefillTests(APITestCase):
    """강사 프로필 수정 폼에 필요한 GET /accounts/me/ 응답을 검증한다."""

    def test_instructor_profile_get_contains_editable_fields(self):
        from config.apps.accounts.models import Instructor, Subject

        user = User.objects.create_user(
            username="teacher@example.com",
            email="teacher@example.com",
            user_name="teacher",
            password="pass1234",
            sex="여성",
            birth_date="1998-03-02",
            region="서울 강남구",
        )
        instructor = Instructor.objects.create(
            user=user,
            university="테스트대학교",
            department="수학과",
            instruction="꼼꼼하게 지도합니다.",
            student_number="2018",
        )
        subject = Subject.objects.create(number=1)
        instructor.subjects.add(subject)
        self.client.force_authenticate(user=user)

        response = self.client.get(reverse("accounts:user-profile"))

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["role"], "instructor")
        self.assertEqual(response.data["sex"], "여성")
        self.assertEqual(response.data["birth_date"], "1998-03-02")
        self.assertEqual(response.data["region"], "서울 강남구")
        self.assertEqual(response.data["instruction"], "꼼꼼하게 지도합니다.")
        self.assertEqual(response.data["subjects"], [str(subject)])


class InstructorAcademicInfoUpdateTests(APITestCase):
    """강사 인증 학력 정보 수정 API를 검증한다."""

    def setUp(self):
        from config.apps.accounts.models import Instructor

        self.user = User.objects.create_user(
            username="academic-teacher@example.com",
            email="academic-teacher@example.com",
            user_name="academic_teacher",
            password="pass1234",
        )
        self.instructor = Instructor.objects.create(
            user=self.user,
            university="기존대학교",
            department="기존학과",
            student_number="2020",
        )
        self.client.force_authenticate(user=self.user)

    def test_patch_updates_university_department_and_student_number(self):
        response = self.client.patch(
            reverse("accounts:signup-instructor"),
            {
                "university": "수정대학교",
                "department": "컴퓨터공학과",
                "student_number": "2024",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.instructor.refresh_from_db()
        self.assertEqual(self.instructor.university, "수정대학교")
        self.assertEqual(self.instructor.department, "컴퓨터공학과")
        self.assertEqual(self.instructor.student_number, "2024")

    def test_patch_limits_instruction_to_300_characters(self):
        accepted = "가" * 300
        accepted_response = self.client.patch(
            reverse("accounts:signup-instructor"),
            {"instruction": accepted},
            format="json",
        )

        self.assertEqual(accepted_response.status_code, 200)
        self.instructor.refresh_from_db()
        self.assertEqual(self.instructor.instruction, accepted)

        rejected_response = self.client.patch(
            reverse("accounts:signup-instructor"),
            {"instruction": "가" * 301},
            format="json",
        )

        self.assertEqual(rejected_response.status_code, 400)
        self.assertIn("instruction", rejected_response.data)

    def test_patch_after_verification_requires_document_resubmission(self):
        from config.apps.pending.models import PendingInstructor

        pending = PendingInstructor.objects.create(
            instructor_profile=self.instructor,
            status=PendingInstructor.Status.VERIFIED,
        )

        response = self.client.patch(
            reverse("accounts:signup-instructor"),
            {"department": "컴퓨터공학과"},
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        pending.refresh_from_db()
        self.assertEqual(
            pending.status,
            PendingInstructor.Status.RESUBMIT_REQUIRED,
        )

    def test_patch_during_review_is_rejected(self):
        from config.apps.pending.models import PendingInstructor

        PendingInstructor.objects.create(
            instructor_profile=self.instructor,
            status=PendingInstructor.Status.PENDING,
        )

        response = self.client.patch(
            reverse("accounts:signup-instructor"),
            {"department": "컴퓨터공학과"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.instructor.refresh_from_db()
        self.assertEqual(self.instructor.department, "기존학과")

class CheckEmailAPIViewTests(APITestCase):
    def setUp(self):
        self.url = reverse("accounts:check-email")
        self.user_email = "testuser@example.com"
        self.user = User.objects.create_user(
            username=self.user_email,
            email=self.user_email,
            password="securepassword123",
            user_name="testuser"
        )

    def test_check_email_missing_parameter(self):
        """이메일 쿼리 매개변수가 없는 경우 400 에러를 반환해야 합니다."""
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "email query parameter required")

    def test_check_email_available(self):
        """존재하지 않는 이메일인 경우 available: True여야 합니다."""
        response = self.client.get(self.url, {"email": "newuser@example.com"})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["available"])

    def test_check_email_taken(self):
        """이미 존재하는 이메일인 경우 available: False여야 합니다."""
        response = self.client.get(self.url, {"email": self.user_email})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["available"])

    def test_check_email_taken_case_insensitive(self):
        """이메일 중복 검사는 대소문자를 구분하지 않아야 합니다."""
        response = self.client.get(self.url, {"email": "TESTUSER@EXAMPLE.COM"})
        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["available"])

    def test_check_email_exclude_current_user(self):
        """현재 로그인된 사용자의 이메일은 중복 검사에서 제외되어 available: True여야 합니다."""
        self.client.force_authenticate(user=self.user)
        response = self.client.get(self.url, {"email": self.user_email})
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.data["available"])


from unittest.mock import patch

class PhoneVerificationTests(APITestCase):
    def setUp(self):
        self.send_url = reverse("accounts:send-auth-sms")
        self.verify_url = reverse("accounts:verify-auth-sms")
        self.phone = "01099998888"
        
        # Mock SMS sending
        self.patcher = patch('config.apps.accounts.views.send_auth_sms', return_value=True)
        self.mock_send_sms = self.patcher.start()
        
        # Mock Throttling to prevent 429 errors in tests
        self.throttle_patcher = patch('rest_framework.throttling.SimpleRateThrottle.allow_request', return_value=True)
        self.mock_throttle = self.throttle_patcher.start()

    def tearDown(self):
        self.patcher.stop()
        self.throttle_patcher.stop()

    def test_send_auth_sms_success(self):
        """전화번호가 제공되면 인증번호가 SMS로 발송(모킹/로그)되고 200 응답과 인증코드를 받아야 합니다."""
        response = self.client.post(self.send_url, {"phone_number": self.phone})
        self.assertEqual(response.status_code, 200)
        self.assertNotIn("code", response.data)
        self.assertEqual(response.data["expires_in"], 180)
        
        from config.apps.accounts.models import PhoneVerification
        verification = PhoneVerification.objects.filter(phone=self.phone).first()
        self.assertIsNotNone(verification)
        from django.contrib.auth.hashers import check_password
        code = self.mock_send_sms.call_args.args[1]
        self.assertNotEqual(verification.code, code)
        self.assertTrue(check_password(code, verification.code))
        self.assertFalse(verification.is_verified)
        self.assertIsNone(verification.user)  # Unregistered user case

    def test_send_auth_sms_failure(self):
        """SMS 발송에 실패하면 400 에러를 반환해야 합니다."""
        self.mock_send_sms.return_value = False
        response = self.client.post(self.send_url, {"phone_number": self.phone})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    def test_send_auth_sms_missing_phone(self):
        """전화번호가 누락되면 400 에러를 반환해야 합니다."""
        response = self.client.post(self.send_url, {})
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    def test_verify_auth_sms_success(self):
        """올바른 인증코드를 입력하면 인증이 완료되고 200 응답을 받아야 합니다."""
        # 1. Send code
        send_response = self.client.post(self.send_url, {"phone_number": self.phone})
        code = self.mock_send_sms.call_args.args[1]

        # 2. Verify code
        verify_response = self.client.post(self.verify_url, {
            "phone_number": self.phone,
            "code": code
        })
        self.assertEqual(verify_response.status_code, 200)
        
        from config.apps.accounts.models import PhoneVerification
        verification = PhoneVerification.objects.filter(phone=self.phone).first()
        self.assertTrue(verification.is_verified)

    def test_verify_auth_sms_invalid_code(self):
        """틀린 인증코드를 입력하면 400 에러를 반환해야 합니다."""
        # 1. Send code
        self.client.post(self.send_url, {"phone_number": self.phone})

        # 2. Verify with wrong code
        verify_response = self.client.post(self.verify_url, {
            "phone_number": self.phone,
            "code": "000000"
        })
        self.assertEqual(verify_response.status_code, 400)
        self.assertIn("error", verify_response.data)

    def test_verify_auth_sms_missing_fields(self):
        """필수 입력값이 누락되면 400 에러를 반환해야 합니다."""
        # missing code
        response = self.client.post(self.verify_url, {"phone_number": self.phone})
        self.assertEqual(response.status_code, 400)

        # missing phone_number
        response = self.client.post(self.verify_url, {"code": "123456"})
        self.assertEqual(response.status_code, 400)


class PhoneChangeSecurityTests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username="phone-change@example.com", email="phone-change@example.com",
            user_name="phone_change", password="Password!123", phone="01011112222",
        )
        self.client.force_authenticate(self.user)

    @patch("rest_framework.throttling.SimpleRateThrottle.allow_request", return_value=True)
    @patch("config.apps.accounts.views.send_auth_sms", return_value=True)
    def test_change_sends_sms_and_only_accepts_latest_code(self, sms, throttle):
        from django.contrib.auth.hashers import check_password
        from config.apps.accounts.models import PhoneVerification

        with patch("config.apps.accounts.views.secrets.randbelow", side_effect=[11111, 122222]):
            first = self.client.post("/accounts/me/phone/request/", {"phone": "01033334444"})
            second = self.client.post("/accounts/me/phone/request/", {"phone": "01033334444"})
        self.assertEqual(first.status_code, 200)
        self.assertEqual(second.status_code, 200)
        self.assertNotIn("code", second.data)
        self.assertEqual(sms.call_count, 2)
        record = PhoneVerification.objects.filter(user=self.user).latest("id")
        self.assertNotEqual(record.code, "222222")
        self.assertTrue(check_password("222222", record.code))
        self.assertEqual(self.client.post("/accounts/me/phone/verify/", {"phone": "01033334444", "code": "111111"}).status_code, 400)
        self.assertEqual(self.client.post("/accounts/me/phone/verify/", {"phone": "01033334444", "code": "222222"}).status_code, 200)
        self.assertEqual(self.client.post("/accounts/me/phone/verify/", {"phone": "01033334444", "code": "222222"}).status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, "01033334444")

    @patch("config.apps.accounts.views.send_auth_sms", return_value=False)
    def test_sms_failure_does_not_create_code(self, sms):
        from config.apps.accounts.models import PhoneVerification

        response = self.client.post("/accounts/me/phone/request/", {"phone": "01033334444"})
        self.assertEqual(response.status_code, 400)
        self.assertFalse(PhoneVerification.objects.filter(user=self.user).exists())

    def test_profile_updates_cannot_bypass_verification(self):
        for path in ("/accounts/me/", "/accounts/signup/student/"):
            response = self.client.patch(path, {"phone": "01033334444"}, format="json")
            self.assertEqual(response.status_code, 400)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, "01011112222")

    @patch("rest_framework.throttling.SimpleRateThrottle.allow_request", return_value=True)
    @patch("config.apps.accounts.views.send_auth_sms", return_value=True)
    def test_existing_app_verifies_then_updates_profile_once(self, sms, throttle):
        from config.apps.accounts.models import PhoneVerification

        phone = "01033334444"
        sent = self.client.post("/accounts/send-auth-sms/", {"phone_number": phone})
        self.assertEqual(sent.status_code, 200)
        record = PhoneVerification.objects.get(user=self.user, phone=phone)
        code = sms.call_args.args[1]
        verified = self.client.post("/accounts/verify-auth-sms/", {"phone_number": phone, "code": code})
        self.assertEqual(verified.status_code, 200)
        saved = self.client.patch("/accounts/me/", {"phone": phone}, format="json")
        self.assertEqual(saved.status_code, 200)
        record.refresh_from_db()
        self.assertIsNotNone(record.used_at)
        self.user.refresh_from_db()
        self.assertEqual(self.user.phone, phone)

    @patch("rest_framework.throttling.SimpleRateThrottle.allow_request", return_value=True)
    @patch("config.apps.accounts.views.send_auth_sms", return_value=True)
    def test_general_verification_cannot_be_used_by_another_user(self, sms, throttle):
        phone = "01033334444"
        self.client.post("/accounts/send-auth-sms/", {"phone_number": phone})
        self.client.post("/accounts/verify-auth-sms/", {"phone_number": phone, "code": sms.call_args.args[1]})
        other = User.objects.create_user(username="other@example.com", user_name="otheruser", password="Password!123")
        self.client.force_authenticate(other)
        response = self.client.patch("/accounts/me/", {"phone": phone}, format="json")
        self.assertEqual(response.status_code, 400)


class PasswordResetAPIViewTests(APITestCase):
    def setUp(self):
        self.request_url = reverse("accounts:password-reset-request")
        self.verify_url = reverse("accounts:password-reset-verify")
        self.confirm_url = reverse("accounts:password-reset-confirm")
        self.phone = "01012345678"
        self.old_password = "OldSecurePass!234"
        self.new_password = "NewSecurePass!567"
        self.user = User.objects.create_user(
            username="password-reset@example.com",
            email="password-reset@example.com",
            password=self.old_password,
            user_name="password_reset_user",
            phone=self.phone,
        )

        self.sms_patcher = patch(
            "config.apps.accounts.views.send_auth_sms",
            return_value=True,
        )
        self.mock_send_sms = self.sms_patcher.start()
        self.throttle_patcher = patch(
            "rest_framework.throttling.SimpleRateThrottle.allow_request",
            return_value=True,
        )
        self.throttle_patcher.start()

    def tearDown(self):
        self.sms_patcher.stop()
        self.throttle_patcher.stop()

    def _request_and_verify(self):
        from config.apps.accounts.models import PhoneVerification

        request_response = self.client.post(
            self.request_url,
            {"phone_number": "010-1234-5678"},
            format="json",
        )
        self.assertEqual(request_response.status_code, 200)
        self.assertNotIn("code", request_response.data)
        from django.conf import settings
        self.assertEqual(request_response.data["expires_in"], settings.PHONE_VERIFICATION_TTL_SECONDS)
        self.mock_send_sms.assert_called_once()

        verification = PhoneVerification.objects.get(
            user=self.user,
            purpose=PhoneVerification.Purpose.PASSWORD_RESET,
        )
        verify_response = self.client.post(
            self.verify_url,
            {"phone_number": self.phone, "code": self.mock_send_sms.call_args.args[1]},
            format="json",
        )
        self.assertEqual(verify_response.status_code, 200)
        return verification, verify_response.data["reset_token"]

    def test_password_reset_flow_changes_password_and_invalidates_token(self):
        from rest_framework.authtoken.models import Token

        old_token = Token.objects.create(user=self.user)
        verification, reset_token = self._request_and_verify()
        response = self.client.post(
            self.confirm_url,
            {
                "reset_token": reset_token,
                "new_password": self.new_password,
                "new_password_confirm": self.new_password,
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200)
        self.user.refresh_from_db()
        verification.refresh_from_db()
        self.assertTrue(self.user.check_password(self.new_password))
        self.assertFalse(self.user.check_password(self.old_password))
        self.assertIsNotNone(verification.used_at)
        self.assertFalse(Token.objects.filter(key=old_token.key).exists())

    def test_reset_token_cannot_be_reused(self):
        _, reset_token = self._request_and_verify()
        payload = {
            "reset_token": reset_token,
            "new_password": self.new_password,
            "new_password_confirm": self.new_password,
        }

        self.assertEqual(
            self.client.post(self.confirm_url, payload, format="json").status_code,
            200,
        )
        second_response = self.client.post(
            self.confirm_url,
            {
                **payload,
                "new_password": "AnotherSecurePass!890",
                "new_password_confirm": "AnotherSecurePass!890",
            },
            format="json",
        )
        self.assertEqual(second_response.status_code, 400)

    def test_unregistered_phone_does_not_send_sms(self):
        response = self.client.post(
            self.request_url,
            {"phone_number": "01099990000"},
            format="json",
        )

        self.assertEqual(response.status_code, 404)
        self.mock_send_sms.assert_not_called()

    def test_invalid_code_does_not_issue_reset_token(self):
        self.client.post(
            self.request_url,
            {"phone_number": self.phone},
            format="json",
        )
        response = self.client.post(
            self.verify_url,
            {"phone_number": self.phone, "code": "000000"},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotIn("reset_token", response.data)

    def test_expired_code_does_not_issue_reset_token(self):
        from datetime import timedelta
        from django.utils import timezone
        from config.apps.accounts.models import PhoneVerification

        self.client.post(
            self.request_url,
            {"phone_number": self.phone},
            format="json",
        )
        verification = PhoneVerification.objects.get(user=self.user)
        PhoneVerification.objects.filter(pk=verification.pk).update(
            created_at=timezone.now() - timedelta(minutes=6)
        )

        response = self.client.post(
            self.verify_url,
            {"phone_number": self.phone, "code": self.mock_send_sms.call_args.args[1]},
            format="json",
        )

        self.assertEqual(response.status_code, 400)
        self.assertNotIn("reset_token", response.data)

    def test_resending_code_invalidates_previous_code(self):
        with patch(
            "config.apps.accounts.views.secrets.randbelow",
            side_effect=[11111, 122222],
        ):
            self.client.post(
                self.request_url,
                {"phone_number": self.phone},
                format="json",
            )
            self.client.post(
                self.request_url,
                {"phone_number": self.phone},
                format="json",
            )

        old_response = self.client.post(
            self.verify_url,
            {"phone_number": self.phone, "code": "111111"},
            format="json",
        )
        latest_response = self.client.post(
            self.verify_url,
            {"phone_number": self.phone, "code": "222222"},
            format="json",
        )

        self.assertEqual(old_response.status_code, 400)
        self.assertEqual(latest_response.status_code, 200)
        self.assertIn("reset_token", latest_response.data)


from config.apps.accounts.models import Student, Instructor, Subject
from config.apps.pending.models import PendingInstructor

class ProfileCheckAPIViewTests(APITestCase):
    def setUp(self):
        self.url = reverse("accounts:profile-check")
        self.student_email = "student@example.com"
        self.student_user = User.objects.create_user(
            username=self.student_email,
            email=self.student_email,
            password="securepassword123",
            user_name="student_user",
            phone="01011112222"
        )
        self.student_profile = Student.objects.create(user=self.student_user)

        self.instructor_email = "instructor@example.com"
        self.instructor_user = User.objects.create_user(
            username=self.instructor_email,
            email=self.instructor_email,
            password="securepassword123",
            user_name="instructor_user",
            phone="01033334444"
        )
        self.instructor_profile = Instructor.objects.create(
            user=self.instructor_user,
            university="Test University",
            department="Test Department"
        )
        self.pending_info = PendingInstructor.objects.create(
            instructor_profile=self.instructor_profile,
            status=PendingInstructor.Status.PENDING
        )

    def test_profile_check_unauthenticated(self):
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 401)

    def test_profile_check_student_only(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user_id"], self.student_user.id)
        self.assertEqual(response.data["email"], self.student_email)
        self.assertEqual(len(response.data["available_roles"]), 1)
        self.assertEqual(response.data["available_roles"][0]["role"], "student")
        self.assertEqual(response.data["available_roles"][0]["status"], "VERIFIED")
        self.assertIsNone(response.data["available_roles"][0]["last_login"])

        # Second hit should have last_login
        response2 = self.client.get(self.url)
        self.assertIsNotNone(response2.data["available_roles"][0]["last_login"])

    def test_profile_check_instructor_only(self):
        self.client.force_authenticate(user=self.instructor_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.data["user_id"], self.instructor_user.id)
        self.assertEqual(response.data["email"], self.instructor_email)
        self.assertEqual(len(response.data["available_roles"]), 1)
        self.assertEqual(response.data["available_roles"][0]["role"], "instructor")
        self.assertEqual(response.data["available_roles"][0]["status"], "PENDING")
        self.assertIsNone(response.data["available_roles"][0]["last_login"])

        # Second hit should have last_login
        response2 = self.client.get(self.url)
        self.assertIsNotNone(response2.data["available_roles"][0]["last_login"])

    def test_profile_check_both_roles(self):
        # Add instructor profile to student user
        instructor_profile = Instructor.objects.create(
            user=self.student_user,
            university="Test University 2"
        )
        PendingInstructor.objects.create(
            instructor_profile=instructor_profile,
            status=PendingInstructor.Status.VERIFIED
        )
        
        self.client.force_authenticate(user=self.student_user)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data["available_roles"]), 2)
        
        roles = {r["role"]: r for r in response.data["available_roles"]}
        self.assertIn("student", roles)
        self.assertIn("instructor", roles)
        self.assertEqual(roles["student"]["status"], "VERIFIED")
        self.assertEqual(roles["instructor"]["status"], "VERIFIED")


class RoleAddAPIViewTests(APITestCase):
    def setUp(self):
        self.url = reverse("accounts:role-add")
        self.student_email = "student2@example.com"
        self.student_user = User.objects.create_user(
            username=self.student_email,
            email=self.student_email,
            password="securepassword123",
            user_name="student_user2",
            phone="01055556666"
        )
        self.student_profile = Student.objects.create(user=self.student_user)

        self.instructor_email = "instructor2@example.com"
        self.instructor_user = User.objects.create_user(
            username=self.instructor_email,
            email=self.instructor_email,
            password="securepassword123",
            user_name="instructor_user2",
            phone="01077778888"
        )
        self.instructor_profile = Instructor.objects.create(
            user=self.instructor_user,
            university="Test University",
            department="Test Department"
        )
        PendingInstructor.objects.create(
            instructor_profile=self.instructor_profile,
            status=PendingInstructor.Status.PENDING
        )

    def test_role_add_unauthenticated(self):
        response = self.client.post(f"{self.url}?role=student")
        self.assertEqual(response.status_code, 401)

    def test_role_add_missing_role_parameter(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.post(self.url)
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    def test_role_add_invalid_role_parameter(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.post(f"{self.url}?role=invalid")
        self.assertEqual(response.status_code, 400)
        self.assertIn("error", response.data)

    def test_role_add_existing_student_role_fails(self):
        self.client.force_authenticate(user=self.student_user)
        response = self.client.post(f"{self.url}?role=student")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "이미 학생 프로필이 존재합니다.")

    def test_role_add_existing_instructor_role_fails(self):
        self.client.force_authenticate(user=self.instructor_user)
        response = self.client.post(f"{self.url}?role=instructor")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["error"], "이미 강사 프로필이 존재합니다.")

    def test_role_add_student_role_to_instructor_success(self):
        self.client.force_authenticate(user=self.instructor_user)
        # Create subjects for testing
        subject1, _ = Subject.objects.get_or_create(number=1)
        subject2, _ = Subject.objects.get_or_create(number=2)

        data = {
            "studentsubject": [subject1.number, subject2.number]
        }
        response = self.client.post(f"{self.url}?role=student", data, format="json")
        self.assertEqual(response.status_code, 201)
        
        # Verify student profile exists
        self.assertTrue(Student.objects.filter(user=self.instructor_user).exists())
        student_profile = Student.objects.get(user=self.instructor_user)
        self.assertEqual(student_profile.subjects.count(), 2)
        
        # Verify response structure
        self.assertEqual(len(response.data["available_roles"]), 2)
        roles = {r["role"]: r for r in response.data["available_roles"]}
        self.assertIn("student", roles)
        self.assertIn("instructor", roles)

    def test_role_add_instructor_role_to_student_success(self):
        self.client.force_authenticate(user=self.student_user)
        # Create subjects for testing
        subject3, _ = Subject.objects.get_or_create(number=3)

        data = {
            "university": "SNU",
            "department": "CS",
            "instruction": "Hello, I am a new instructor",
            "student_number": "2020-12345",
            "instructorsubject": f"[{subject3.number}]"
        }
        response = self.client.post(f"{self.url}?role=instructor", data, format="json")
        self.assertEqual(response.status_code, 201)

        # 강사 역할을 추가하되, 자격 서류 심사는 마이페이지 제출 전까지 생성하지 않는다.
        self.assertTrue(Instructor.objects.filter(user=self.student_user).exists())
        instructor_profile = Instructor.objects.get(user=self.student_user)
        self.assertEqual(instructor_profile.university, "SNU")
        self.assertEqual(instructor_profile.department, "CS")
        self.assertEqual(instructor_profile.instruction, "Hello, I am a new instructor")
        self.assertEqual(instructor_profile.student_number, "2020-12345")
        self.assertEqual(instructor_profile.subjects.count(), 1)
        
        self.assertFalse(
            PendingInstructor.objects.filter(
                instructor_profile=instructor_profile
            ).exists()
        )
        roles = {item["role"]: item for item in response.data["available_roles"]}
        self.assertEqual(roles["instructor"]["status"], "NOT_SUBMITTED")
