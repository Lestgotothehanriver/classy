import React, { useContext, useEffect, useRef, useState } from "react";
import { Eye, EyeOff, Search } from "lucide-react";
import { api, errorText } from "./api";
import {
  AcademicFields,
  Btn,
  Ctx,
  FieldLabel,
  RegionFields,
} from "./shared";
import { SubjectPicker } from "./studio";

const appPasswordPattern =
  /^(?=.*[A-Za-z])(?=.*\d)(?=.*[^A-Za-z\d\s])(?!.*\s).{8,16}$/;

const authPaths = {
  login: "/login",
  signup: "/signup",
  reset: "/password-reset",
};
const authNoticeStorageKey = "classy_auth_notice";

function fieldError(field, message) {
  return Object.assign(new Error(message), { field });
}

function FieldError({ message }) {
  return message ? <span className="error" role="alert">{message}</span> : null;
}

function formatPhoneNumber(value) {
  const digits = value.replace(/\D/g, "").slice(0, 11);
  if (digits.length <= 3) return digits;
  if (digits.length <= 7) return `${digits.slice(0, 3)}-${digits.slice(3)}`;
  const middleEnd = digits.length === 10 ? 6 : 7;
  return `${digits.slice(0, 3)}-${digits.slice(3, middleEnd)}-${digits.slice(middleEnd)}`;
}

function signupBirthDateMax() {
  const today = new Date();
  today.setFullYear(today.getFullYear() - 14);
  const month = String(today.getMonth() + 1).padStart(2, "0");
  const day = String(today.getDate()).padStart(2, "0");
  return `${today.getFullYear()}-${month}-${day}`;
}

function splitRealName(value) {
  const parts = value.trim().split(/\s+/).filter(Boolean);
  if (parts.length >= 2)
    return { lastName: parts[0], firstName: parts.slice(1).join(" ") };
  const [name = ""] = parts;
  return name.length >= 2
    ? { lastName: name.slice(0, 1), firstName: name.slice(1) }
    : { lastName: "", firstName: name };
}

// Mirrors SignupAccountView, SignupVerifyPhoneView and the role-specific surveys.
export function Auth({ initial = "login" }) {
  const { setUser, setRole, subjects } = useContext(Ctx);
  const mode = initial;
  const [role, roleSet] = useState("student");
  const [fieldErrors, setFieldErrors] = useState({});
  const formRef = useRef(null);
  useEffect(() => {
    if (Object.keys(fieldErrors).length)
      formRef.current?.querySelector('[role="alert"]')?.scrollIntoView({ block: "center", behavior: "smooth" });
  }, [fieldErrors]);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState("");
  const [phone, setPhone] = useState(""),
    [code, setCode] = useState("");
  const [sent, setSent] = useState(false),
    [verified, setVerified] = useState(false);
  const [resetToken, setResetToken] = useState("");
  const [resendAt, setResendAt] = useState(0);
  const [expiresAt, setExpiresAt] = useState(0);
  const [now, setNow] = useState(Date.now());
  const resendSeconds = Math.max(0, Math.ceil((resendAt - now) / 1000));
  const remainingSeconds = Math.max(0, Math.ceil((expiresAt - now) / 1000));
  const expired = sent && !verified && expiresAt > 0 && remainingSeconds === 0;
  useEffect(() => {
    if (!resendAt && !expiresAt) return;
    const timer = setInterval(() => {
      const current = Date.now();
      setNow(current);
      if (current >= Math.max(resendAt, expiresAt)) clearInterval(timer);
    }, 1000);
    return () => clearInterval(timer);
  }, [resendAt, expiresAt]);
  const [notice, setNotice] = useState(() => {
    const savedNotice = sessionStorage.getItem(authNoticeStorageKey) || "";
    sessionStorage.removeItem(authNoticeStorageKey);
    return savedNotice;
  });
  const [isPasswordVisible, setIsPasswordVisible] = useState(false);
  const [isConfirmPasswordVisible, setIsConfirmPasswordVisible] =
    useState(false);
  const [selectedSubjectIds, setSelectedSubjectIds] = useState([]);
  const [isSubjectPickerOpen, setIsSubjectPickerOpen] = useState(false);
  const [birthDate, setBirthDate] = useState("");
  function clearField(field) {
    setFieldErrors((current) => {
      if (!current[field]) return current;
      const next = { ...current };
      delete next[field];
      return next;
    });
  }
  async function run(fn, fallbackField) {
    setBusy(true);
    setError("");
    setFieldErrors({});
    setNotice("");
    try {
      await fn();
    } catch (e) {
      const aliases = { first_name: "real_name", last_name: "real_name", studentsubject: "subjects", instructorsubject: "subjects", new_password: "password", new_password_confirm: "confirm" };
      const fields = ["email", "real_name", "phone", "code", "password", "confirm", "user_name", "birth_date", "sex", "region", "subjects", "university", "department", "student_number", "instruction", "agreed_age", "agreed_terms", "agreed_privacy"];
      const mapped = {};
      if (e.field) mapped[e.field] = e.message;
      else if (e.data && typeof e.data === "object" && !Array.isArray(e.data)) {
        for (const [key, value] of Object.entries(e.data)) {
          const field = aliases[key] || key;
          if (fields.includes(field)) mapped[field] = errorText(value);
        }
      }
      if (Object.keys(mapped).length) setFieldErrors(mapped);
      else if (fallbackField) setFieldErrors({ [fallbackField]: e.message });
      else setError(e.message);
    } finally {
      setBusy(false);
    }
  }
  function switchMode(next) {
    location.assign(authPaths[next]);
  }
  function openPolicy(path) {
    window.open(path, "_blank", "noopener,noreferrer");
  }
  async function authenticate(data, preferred) {
    if (!data.token)
      throw new Error("로그인 정보를 받지 못했습니다. 다시 로그인해 주세요.");
    sessionStorage.setItem("classy_token", data.token);
    const roles = data.available_roles || [{ role: preferred }];
    sessionStorage.setItem("classy_roles", JSON.stringify(roles));
    try {
      const profile = await api("/accounts/me/");
      setUser(profile);
      setRole(preferred || roles[0]?.role || profile.role);
      location.assign("/home");
    } catch (e) {
      sessionStorage.removeItem("classy_token");
      sessionStorage.removeItem("classy_roles");
      throw e;
    }
  }
  function sms(verify) {
    if (!verify && (verified || busy || Date.now() < resendAt)) return;
    if (verify && expiresAt && Date.now() >= expiresAt) {
      setNow(Date.now());
      return;
    }
    run(async () => {
      if (!/^01\d{8,9}$/.test(phone))
        throw fieldError("phone", "휴대전화 번호를 확인해 주세요.");
      if (mode === "signup" && !verify) {
        const phoneCheck = await api(
          "/accounts/check-phone/?phone=" + encodeURIComponent(phone),
        );
        if (phoneCheck.exists)
          throw fieldError("phone", "이미 가입된 휴대전화 번호입니다. 로그인 또는 비밀번호 찾기를 이용해 주세요.");
      }
      const prefix =
        mode === "reset" ? "/accounts/password-reset/" : "/accounts/";
      const path =
        mode === "reset"
          ? verify
            ? "verify/"
            : "request/"
          : verify
            ? "verify-auth-sms/"
            : "send-auth-sms/";
      const requestStartedAt = Date.now();
      const result = await api(prefix + path, {
        method: "POST",
        body: { phone_number: phone, ...(verify ? { code } : {}) },
      });
      if (verify) {
        setVerified(true);
        setResendAt(0);
        setExpiresAt(0);
        setResetToken(result.reset_token || "");
      } else {
        const sentAt = Date.now();
        setNow(sentAt);
        setResendAt(sentAt + 60000);
        const validity = Number(result?.expires_in);
        setExpiresAt(Number.isFinite(validity) && validity > 0 ? requestStartedAt + validity * 1000 : 0);
        setCode("");
        setSent(true);
        setVerified(false);
      }
    }, verify ? "code" : "phone");
  }
  function submit(e) {
    e.preventDefault();
    const f = new FormData(e.currentTarget),
      values = Object.fromEntries(f);
    run(async () => {
      if (mode === "login")
        return authenticate(
          await api("/accounts/login/", {
            method: "POST",
            body: { email: values.email.trim(), password: values.password },
          }),
        );
      if (values.password !== values.confirm)
        throw fieldError("confirm", "비밀번호가 서로 다릅니다.");
      if (!appPasswordPattern.test(values.password))
        throw fieldError("password",
          "비밀번호는 영문, 숫자, 특수문자를 포함해 8자 이상 16자 이하로 입력해주세요.",
        );
      if (!verified) throw fieldError("phone", "휴대전화 인증을 완료해 주세요.");
      if (mode === "reset") {
        await api("/accounts/password-reset/confirm/", {
          method: "POST",
          body: {
            reset_token: resetToken,
            new_password: values.password,
            new_password_confirm: values.confirm,
          },
        });
        const resetConfirmation =
          "비밀번호를 변경했습니다. 새 비밀번호로 로그인해 주세요.";
        sessionStorage.setItem(authNoticeStorageKey, resetConfirmation);
        location.assign(authPaths.login);
        return;
      }
      const subjectLimit = role === "instructor" ? 3 : 9;
      if (!selectedSubjectIds.length)
        throw fieldError("subjects", "관심 과목을 설정해주세요.");
      if (selectedSubjectIds.length > subjectLimit)
        throw fieldError("subjects", `과목은 최대 ${subjectLimit}개까지 선택할 수 있습니다.`);
      if (role === "instructor" && !values.university)
        throw fieldError("university", "학교를 선택해주세요.");
      const email = values.email.trim().toLowerCase();
      const emailCheck = await api(
        "/accounts/check-email/?email=" + encodeURIComponent(email),
      );
      if (!emailCheck.available)
        throw fieldError("email",
          "이미 사용 중인 이메일입니다. 로그인 또는 비밀번호 찾기를 이용해 주세요.",
        );
      const nameCheck = await api(
        "/accounts/check-username/?user_name=" +
          encodeURIComponent(values.user_name.trim()),
      );
      if (!nameCheck.available) throw fieldError("user_name", "이미 사용 중인 닉네임입니다.");
      const selected = selectedSubjectIds;
      const name = splitRealName(values.real_name);
      const body = {
        email,
        password: values.password,
        user_name: values.user_name.trim(),
        first_name: name.firstName,
        last_name: name.lastName,
        phone,
        region: values.region,
        sex: values.sex,
        birth_date: values.birth_date,
        agreed_age: values.agreed_age === "true",
        agreed_terms: values.agreed_terms === "true",
        agreed_privacy: values.agreed_privacy === "true",
        agreed_marketing: values.marketing === "on",
      };
      if (role === "student") body.studentsubject = selected;
      else
        Object.assign(body, {
          university: values.university,
          department: values.department,
          student_number: values.student_number,
          instruction: values.instruction,
          instructorsubject: JSON.stringify(selected),
        });
      await authenticate(
        await api("/accounts/signup/" + role + "/", { method: "POST", body }),
        role,
      );
    });
  }
  return (
    <main className="auth-page">
      <section
        className={`auth-page-content${mode === "signup" || mode === "reset" ? " wide" : ""}`}
      >
        <div className="auth-page-scroll">
          <div className="auth-page-body">
          <div className="login-intro">
        <div className="auth-page-topbar">
          <img src="/app-icons/logo.svg" alt="CLASSY" />
          <h1 className="auth-page-hero">
            {mode === "login"
              ? "로그인"
              : mode === "signup"
                ? "회원가입"
                : "비밀번호 찾기"}
          </h1>
        </div>
        <h3>
          {mode === "login"
            ? "다시 만나서 반가워요!"
            : mode === "signup"
              ? "클래씨에 처음 오신 것을 환영해요!"
              : "가입할 때 등록하신 휴대전화 번호를 입력해주세요."}
        </h3>
        <h4>
          {mode === "login"
            ? "이메일과 비밀번호로 로그인 해주세요."
            : mode === "signup"
              ? "클래씨에서 사용할 회원님의 정보를 입력해주세요."
              : "휴대전화 인증 후 비밀번호를 재설정할 수 있어요."}
        </h4>
      </div>
      {mode === "signup" && (
        <div className="actions">
          <Btn
            className={role === "student" ? "primary" : ""}
            onClick={() => roleSet("student")}
          >
            학생으로 가입
          </Btn>
          <Btn
            className={role === "instructor" ? "primary" : ""}
            onClick={() => roleSet("instructor")}
          >
            선생님으로 가입
          </Btn>
        </div>
      )}
      <form ref={formRef} className="form" onSubmit={submit} onChange={(event) => { if (event.target.name) clearField(event.target.name); }}>
        <fieldset disabled={busy} className="form-fields">
          {mode !== "reset" && (
            <label>
              <FieldLabel required>이메일</FieldLabel>
              <input
                name="email"
                type="email"
                autoComplete="username"
                required
                placeholder="이메일 주소를 입력해주세요."
              />
              <FieldError message={fieldErrors.email} />
            </label>
          )}
          {mode !== "login" && (
            <>
              {mode === "signup" && (
                <label>
                  <FieldLabel required>이름</FieldLabel>
                  <input
                    name="real_name"
                    required
                    autoComplete="name"
                    placeholder="실명을 입력해주세요."
                  />
                  <FieldError message={fieldErrors.real_name} />
                </label>
              )}
              <label>
                <FieldLabel required>휴대전화 번호</FieldLabel>
                <input
                  type="tel"
                  aria-label="휴대전화 번호"
                  className={verified ? "auth-phone-verified" : undefined}
                  value={formatPhoneNumber(phone)}
                  disabled={verified}
                  onChange={(e) => {
                    setPhone(e.target.value.replace(/\D/g, "").slice(0, 11));
                    setVerified(false);
                    setSent(false);
                    setExpiresAt(0);
                    setCode("");
                    setResetToken("");
                    clearField("phone");
                  }}
                  inputMode="numeric"
                  autoComplete="tel"
                  required
                  placeholder="'-' 없이 전화번호를 입력해주세요."
                />
                <FieldError message={fieldErrors.phone} />
                {verified && <small role="status">휴대전화 인증을 완료했습니다.</small>}
                {sent && !verified && <small role="status">인증번호를 보냈습니다. 수신한 문자를 확인해 주세요.</small>}
              </label>
              <Btn type="button" className={verified ? "auth-phone-verified" : ""} disabled={busy || verified || resendSeconds > 0} onClick={() => sms(false)}>
                {verified ? "인증 완료" : resendSeconds > 0 ? `인증번호 다시 받기 (${resendSeconds}초)` : sent ? "인증번호 다시 받기" : "인증번호 받기"}
              </Btn>
              {sent && !verified && (
                <div className="form">
                  <label>
                    인증번호
                    <input
                      aria-label="인증번호"
                      inputMode="numeric"
                      value={code}
                      maxLength={6}
                      disabled={expired}
                      onChange={(e) => { setCode(e.target.value); clearField("code"); }}
                      placeholder="인증번호(6자리)를 입력해주세요."
                      autoComplete="one-time-code"
                    />
                    <FieldError message={fieldErrors.code} />
                    {expired ? (
                      <small role="status">인증번호가 만료되었습니다. 다시 받아주세요.</small>
                    ) : expiresAt > 0 && (
                      <small>남은 유효시간 {String(Math.floor(remainingSeconds / 60)).padStart(2, "0")}:{String(remainingSeconds % 60).padStart(2, "0")}</small>
                    )}
                  </label>
                  <Btn type="button" disabled={expired} onClick={() => sms(true)}>
                    인증 확인
                  </Btn>
                </div>
              )}
            </>
          )}
          <label>
            <FieldLabel required>
              {mode === "reset" ? "새 비밀번호" : "비밀번호"}
            </FieldLabel>
            <span className="password-field">
              <input
                name="password"
                type={isPasswordVisible ? "text" : "password"}
                required
                minLength={mode === "login" ? 1 : 8}
                maxLength={mode === "login" ? undefined : 16}
                autoComplete={
                  mode === "login" ? "current-password" : "new-password"
                }
                placeholder={mode === "login" ? "비밀번호를 입력해주세요." : "새 비밀번호를 입력해주세요."}
              />
              <button
                type="button"
                className="password-visibility-toggle"
                onClick={() => setIsPasswordVisible((visible) => !visible)}
                aria-label={
                  isPasswordVisible ? "비밀번호 숨기기" : "비밀번호 보기"
                }
                aria-pressed={isPasswordVisible}
              >
                {isPasswordVisible ? <EyeOff size={20} /> : <Eye size={20} />}
              </button>
            </span>
            {mode !== "login" && (
              <small>영문, 숫자, 특수문자를 포함해 8~16자로 입력해주세요.</small>
            )}
            <FieldError message={fieldErrors.password} />
          </label>
          {mode !== "login" && (
            <label>
              <FieldLabel required>비밀번호 확인</FieldLabel>
              <span className="password-field">
                <input
                  name="confirm"
                  type={isConfirmPasswordVisible ? "text" : "password"}
                  required
                  minLength={8}
                  maxLength={16}
                  autoComplete="new-password"
                  placeholder={mode === "login" ? "비밀번호를 다시 입력해주세요." : "새 비밀번호를 다시 입력해주세요."}
                />
                <button
                  type="button"
                  className="password-visibility-toggle"
                  onClick={() =>
                    setIsConfirmPasswordVisible((visible) => !visible)
                  }
                  aria-label={
                    isConfirmPasswordVisible
                      ? "비밀번호 확인 숨기기"
                      : "비밀번호 확인 보기"
                  }
                  aria-pressed={isConfirmPasswordVisible}
                >
                  {isConfirmPasswordVisible ? (
                    <EyeOff size={20} />
                  ) : (
                    <Eye size={20} />
                  )}
                </button>
              </span>
              <FieldError message={fieldErrors.confirm} />
            </label>
          )}
          {mode === "signup" && (
            <>
              <label>
                <FieldLabel required>닉네임</FieldLabel>
                <input
                  name="user_name"
                  required
                  minLength={2}
                  maxLength={13}
                  pattern="[A-Za-z0-9가-힣]+"
                  title="닉네임은 공백이나 특수문자 없이 2자 이상 13자 이하로 입력해주세요."
                  placeholder="사용하실 닉네임을 입력해주세요."
                />
                <small>공백·특수문자 없이 2~13자로 입력해주세요.</small>
                <FieldError message={fieldErrors.user_name} />
              </label>
              <div className="form-columns">
                <label>
                  <FieldLabel required>생년월일</FieldLabel>
                  <span className={`date-field${birthDate ? " has-value" : ""}`}>
                    <input
                      className="birth-date-input"
                      name="birth_date"
                      type="date"
                      value={birthDate}
                      onChange={(event) => setBirthDate(event.target.value)}
                      required
                      min={signupBirthDateMax().slice(0, 4) - 100 + "-01-01"}
                      max={signupBirthDateMax()}
                      data-placeholder="생년월일 선택"
                    />
                    <span className="date-placeholder" aria-hidden="true">
                      생년월일 선택
                    </span>
                  </span>
                  <FieldError message={fieldErrors.birth_date} />
                </label>
                <label>
                  <FieldLabel required>성별</FieldLabel>
                  <select name="sex" required defaultValue="">
                    <option value="" disabled>
                      성별 선택
                    </option>
                    <option>남성</option>
                    <option>여성</option>
                  </select>
                  <FieldError message={fieldErrors.sex} />
                </label>
              </div>
              <RegionFields required showRequiredLabel error={fieldErrors.region} onFieldChange={() => clearField("region")} />
              <div className="chip-form-field">
              <div className="subject-field">
                <FieldLabel required>
                  {role === "instructor" ? "전문 수업 과목" : "관심 과목"}
                </FieldLabel>
                <button
                  type="button"
                  className="subject-picker-trigger"
                  aria-label="관심 과목 선택"
                  onClick={() => setIsSubjectPickerOpen(true)}
                >
                  <span>
                    {selectedSubjectIds.length
                      ? `${selectedSubjectIds.length}/${role === "instructor" ? 3 : 9}개 과목 선택됨`
                      : `${role === "instructor" ? "전문 수업 과목" : "관심 과목"}을 선택해주세요. (최대 ${role === "instructor" ? 3 : 9}개)`}
                  </span>
                  <Search size={24} aria-hidden="true" />
                </button>
              </div>
              <FieldError message={fieldErrors.subjects} />
              {selectedSubjectIds.length > 0 && (
                <div className="subject-chips" aria-label="선택된 관심 과목">
                  {selectedSubjectIds.map((subjectId) => {
                    const subject = subjects.find(
                      (item) => item.number === subjectId,
                    );
                    if (!subject) return null;
                    return (
                      <button
                        type="button"
                        key={subject.number}
                        onClick={() =>
                          setSelectedSubjectIds((ids) =>
                            ids.filter((id) => id !== subject.number),
                          )
                        }
                        aria-label={`${subject.name} 선택 취소`}
                      >
                        {subject.name} <span aria-hidden="true">×</span>
                      </button>
                    );
                  })}
                </div>
              )}
              </div>
              {role === "instructor" && (
                <>
                  <AcademicFields showRequiredLabel schoolSearch errors={fieldErrors} onFieldChange={clearField} />
                  <label>
                    <FieldLabel required>한 줄 소개</FieldLabel>
                    <textarea name="instruction" rows={3} required maxLength={300} />
                    <FieldError message={fieldErrors.instruction} />
                  </label>
                  <p className="form-note">
                    가입 후 마이페이지에서 학력 인증 서류를 제출할 수 있습니다.
                  </p>
                </>
              )}
              <label className="check-label">
                <input
                  type="checkbox"
                  name="agreed_age"
                  value="true"
                  required
                />
                <span>[필수] 만 14세 이상입니다.</span>
              </label>
              <FieldError message={fieldErrors.agreed_age} />
              <label className="check-label">
                <input
                  type="checkbox"
                  name="agreed_terms"
                  value="true"
                  required
                />
                <span>[필수] 서비스 이용약관 동의</span>
                <button
                  type="button"
                  className="terms-view-button"
                  onClick={() => openPolicy("/service-terms")}
                  aria-label="서비스 이용약관 보기"
                >
                  보기
                </button>
              </label>
              <FieldError message={fieldErrors.agreed_terms} />
              <label className="check-label">
                <input
                  type="checkbox"
                  name="agreed_privacy"
                  value="true"
                  required
                />
                <span>[필수] 개인정보 수집 및 이용 동의</span>
                <button
                  type="button"
                  className="terms-view-button"
                  onClick={() => openPolicy("/privacy")}
                  aria-label="개인정보 수집 및 이용 보기"
                >
                  보기
                </button>
              </label>
              <FieldError message={fieldErrors.agreed_privacy} />
              <label className="check-label">
                <input type="checkbox" name="marketing" />
                [선택] 마케팅 정보 수신 동의
              </label>
            </>
          )}
          {mode === "login" && notice && (
            <p role="status" className="form-note">
              {notice}
            </p>
          )}
          {error && (
            <p role="alert" className="error">
              {error}
            </p>
          )}
          <Btn className="primary full" disabled={busy}>
            {busy
              ? "처리 중…"
              : mode === "login"
                ? "로그인"
                : mode === "signup"
                  ? "회원가입"
                  : "비밀번호 변경"}
          </Btn>
        </fieldset>
      </form>
      {isSubjectPickerOpen && (
        <SubjectPicker
          subjects={subjects}
          selectedIds={selectedSubjectIds}
          onChange={(ids) => { setSelectedSubjectIds(ids); clearField("subjects"); }}
          onClose={() => setIsSubjectPickerOpen(false)}
          maxSelections={role === "instructor" ? 3 : 9}
        />
      )}
        <div className="auth-links">
          {mode !== "login" && (
            <button onClick={() => switchMode("login")}>
              로그인으로 돌아가기
            </button>
          )}
          {mode === "reset" && (
            <span className="auth-link-divider" aria-hidden="true" />
          )}
          {mode !== "signup" && (
            <button onClick={() => switchMode("signup")}>회원가입</button>
          )}
          {mode === "login" && (
            <>
              <span className="auth-link-divider" aria-hidden="true" />
              <button onClick={() => switchMode("reset")}>비밀번호 찾기</button>
            </>
          )}
        </div>
      </div>
      </div>
      </section>
    </main>
  );
}
