const origin=process.env.CLASSY_TEST_ORIGIN || 'http://127.0.0.1:4173';
import { mkdirSync } from "node:fs";
mkdirSync("test-results", { recursive: true });
import { chromium } from "@playwright/test";
import assert from "node:assert/strict";
const browser = await chromium.launch({
  headless: true,
  executablePath: process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE,
});
const page = await browser.newPage({ viewport: { width: 1440, height: 1000 } }),
  errors = [],
  writes = [],
  apiPaths = [];
page.on("pageerror", (e) => errors.push(e.message));
page.on("console",m=>{if(m.type()==="error")errors.push(m.text());});
let role = "student",
  created = false,
  phoneAlreadyRegistered = false,
  settleableRevenue = 1000,
  lectureCatalogRequests = 0;
const subjects = [
  { number: 36, name: "미적분 I" },
  { number: 196, name: "Python" },
];
const schools = [
  {
    name: "테스트 대학교",
    type: "대학교",
    departments: ["컴퓨터공학과"],
  },
];
const lecture = {
  id: 7,
  title: "실제 형식의 강의",
  content: "기초부터 배우기",
  subjects: [36],
  price: 1000,
  is_active: true,
  view_count: 3,
};
const officialCreator = {
  id: 99,
  user: 99,
  user_name: "클래씨 운영자",
  profile_image: "https://example.invalid/official.png",
  is_official_creator: true,
};
const chatSummary = {
  id: 42,
  opponent_info: {
    user_id: 2,
    user_name: "채팅 상대",
  },
  last_message: { text: "안녕하세요" },
  initiated_by: 2,
  is_accepted: true,
};
const chatDetail = {
  ...chatSummary,
  messages: [
    {
      id: 1,
      sender: 2,
      sender_nickname: "채팅 상대",
      text: "안녕하세요",
      created_at: "2026-01-01T09:00:00Z",
    },
  ],
};
await page.route("**/api/**", async (route) => {
  const req = route.request(),
    path = new URL(req.url()).pathname.replace("/api", "");
  apiPaths.push(path);
  let d = [],
    status = 200;
  if (req.method() !== "GET")
    writes.push({
      path,
      method: req.method(),
      body: req.headers()["content-type"]?.includes("application/json")
        ? req.postDataJSON()
        : req.postData(),
    });
  if (path === "/accounts/subjects/") d = subjects;
  else if (path === "/accounts/check-phone/") d = { exists: phoneAlreadyRegistered };
  else if (
    path === "/accounts/check-email/" ||
    path === "/accounts/check-username/"
  )
    d = { available: true };
  else if (path === "/accounts/send-auth-sms/") d = { message: "sent", expires_in: 180 };
  else if (path === "/accounts/password-reset/request/") d = { message: "sent", expires_in: 300 };
  else if (path === "/accounts/verify-auth-sms/") d = { message: "verified" };
  else if (path === "/accounts/password-reset/verify/")
    d = { reset_token: "one-time-test-token" };
  else if (path.startsWith("/accounts/signup/")) {
    role = path.includes("instructor") ? "instructor" : "student";
    d = { token: "test-token", available_roles: [{ role }] };
  } else if (path === "/accounts/me/")
    d = {
      id: 1,
      nickname: "웹 회원",
      role,
      cash: 1000,
      email: "test@example.invalid",
    };
  else if (path === "/accounts/profile-check/")
    d = { available_roles: [{ role }] };
  else if (path === "/chatrooms/") d = [chatSummary];
  else if (path === "/chatrooms/42/") d = chatDetail;
  else if (path === "/support/conversations/") d = [];
  else if (path === "/tutoring/resources/") d = [];
  else if (path === "/lectures/") {
    lectureCatalogRequests += 1;
    d = { count: 1, results: [lecture], next: null };
  } else if (path === "/tutoring/instructors/99/") d = officialCreator;
  else if (path === "/mypage/instructor/uploaded-lectures/")
    d = created ? [lecture] : [];
  else if (path === "/lectures/write/") {
    created = true;
    d = lecture;
  } else if (path === "/mypage/instructor/settlement-info/")
    d = { total_revenue: 1000, settleable_revenue: settleableRevenue };
  else if (path === "/pending/") d = { exists: false };
  else if (path === "/tutoring/instructor-info/mine/") {
    d = null;
    status = 204;
  }
  await route.fulfill({
    status,
    contentType: "application/json",
    body: status === 204 ? "" : JSON.stringify(d),
  });
});
await page.route("**/schools.json", (route) =>
  route.fulfill({
    contentType: "application/json",
    body: JSON.stringify(schools),
  }),
);
try {
  await page.goto(origin+"/#lectures");
  await page
    .getByRole("heading", { name: "로그인/회원가입이 필요한 기능이에요" })
    .waitFor();
  await page
    .getByRole("button", { name: "로그인/회원가입 하러가기", exact: true })
    .click();
  await page.waitForURL("**/login");
  await page.getByRole("button", { name: "회원가입", exact: true }).click();
  await page.waitForURL("**/signup");
  await page.getByLabel("이메일", { exact: true }).fill("test@example.invalid");
  await page.getByLabel("이름", { exact: true }).fill("웹 회원");
  await page.getByLabel("휴대전화 번호", { exact: true }).fill("01012345678");
  phoneAlreadyRegistered = true;
  await page.getByRole("button", { name: "인증번호 받기", exact: true }).click();
  await page.getByText("이미 가입된 휴대전화 번호입니다. 로그인 또는 비밀번호 찾기를 이용해 주세요.").waitFor();
  assert.equal(await page.getByRole("alert").locator("..").locator('input[type="tel"]').count(), 1);
  assert.equal(writes.filter((x) => x.path === "/accounts/send-auth-sms/").length, 0);
  phoneAlreadyRegistered = false;
  await page
    .getByRole("button", { name: "인증번호 받기", exact: true })
    .click();
  await page.getByLabel("인증번호", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "인증 확인", exact: true }).click();
  await page.getByText("휴대전화 인증을 완료했습니다.").waitFor();
  assert.equal(await page.getByText("휴대전화 인증을 완료했습니다.").count(), 1);
  assert.equal(await page.getByText("인증번호를 보냈습니다. 수신한 문자를 확인해 주세요.").count(), 0);
  assert.equal(await page.locator('input[type="tel"]').isDisabled(), true);
  assert.equal(await page.getByRole("button", { name: "인증 완료", exact: true }).count(), 0);
  assert.equal(await page.getByRole("button", { name: /인증번호 다시 받기/ }).count(), 0);
  await page.getByLabel("비밀번호", { exact: true }).fill("TestPassword1!");
  await page.getByLabel("비밀번호 확인", { exact: true }).fill("TestPassword1!");
  await page.getByLabel("닉네임", { exact: true }).fill("웹 회원");
  await page.getByLabel("생년월일", { exact: true }).fill("2000-01-01");
  await page.getByLabel("성별", { exact: true }).selectOption("남성");
  await page.getByLabel("활동 지역 시/도").selectOption("서울");
  await page.getByLabel("활동 지역 시·군·구").selectOption("강남구");
  await page.getByRole("button", { name: "관심 과목 선택" }).click();
  await page.getByRole("button", { name: "고등수학" }).click();
  await page.getByRole("button", { name: "미적분 I" }).click();
  await page.getByRole("button", { name: "선택 완료" }).click();
  const requiredChecks = page.getByRole("checkbox").filter({ visible: true });
  await requiredChecks.nth(0).check();
  await requiredChecks.nth(1).check();
  await requiredChecks.nth(2).check();
  await page.getByRole("button", { name: "회원가입", exact: true }).click();
  await page.getByRole("heading", { name: "웹 회원님, 반가워요." }).waitFor();
  await page.goto(origin + "/#lectures");
  await page.getByRole("heading", { name: "실제 형식의 강의" }).waitFor();
  const studentBrowseMenu = page.getByRole("navigation", {
    name: "목록 메뉴",
  });
  assert.equal(
    await studentBrowseMenu.getByRole("link", { name: "학생 찾기" }).count(),
    0,
  );
  assert.equal(
    await studentBrowseMenu.getByRole("link", { name: "선생님 찾기" }).count(),
    1,
  );
  await page
    .locator(".side-filters")
    .getByRole("button", { name: "과목", exact: true })
    .click();
  const subjectFilterDialog = page.getByRole("dialog", { name: "과목" });
  await subjectFilterDialog
    .getByRole("button", { name: "고등수학", exact: true })
    .click();
  await subjectFilterDialog
    .getByRole("button", { name: "미적분 I", exact: true })
    .click();
  await subjectFilterDialog.getByRole("button", { name: "적용", exact: true }).click();
  assert.equal(
    await page.getByRole("button", { name: "미적분 I 필터 삭제" }).count(),
    1,
  );
  assert.equal(
    await page.locator(".filter-trigger.active").count(),
    1,
  );
  await page.getByRole("button", { name: "미적분 I 필터 삭제" }).click();
  assert.equal(
    await page.getByRole("button", { name: "미적분 I 필터 삭제" }).count(),
    0,
  );
  await page.getByRole("button", { name: "필터", exact: true }).click();
  const filterDialog = page.getByRole("dialog");
  await filterDialog.getByRole("tab", { name: "금액", exact: true }).click();
  await filterDialog.getByRole("button", { name: "무료 강의", exact: true }).click();
  await filterDialog
    .getByRole("button", { name: "필터 적용", exact: true })
    .click();
  assert.equal(
    await page.getByRole("button", { name: "무료 강의 필터 삭제" }).count(),
    1,
  );
  assert.equal(
    await page.locator(".filter-trigger.active").count(),
    1,
  );
  await page.getByRole("button", { name: "무료 강의 필터 삭제" }).click();
  assert.equal(
    await page.getByRole("button", { name: "무료 강의 필터 삭제" }).count(),
    0,
  );
  const signup = writes.find((x) => x.path === "/accounts/signup/student/");
  assert.equal(signup.body.phone, "01012345678");
  assert.deepEqual(signup.body.studentsubject, [36]);
  assert.equal(signup.body.agreed_age, true);
  assert.equal(signup.body.agreed_terms, true);
  assert.equal(signup.body.agreed_privacy, true);
  assert.equal(signup.body.agreed_marketing, false);
  await page.goto(origin + "/#profile");
  await page.getByRole("heading", { name: "마이페이지" }).waitFor();
  assert.equal(await page.getByText("빠른 메뉴", { exact: true }).count(), 1);
  assert.equal(await page.getByRole("button", { name: /과외 관리/ }).count(), 1);
  assert.equal(await page.getByRole("button", { name: /강의 관리/ }).count(), 1);
  assert.equal(await page.getByRole("button", { name: /캐시 관리/ }).count(), 1);
  assert.equal(await page.getByRole("button", { name: "차단 상대방 관리" }).count(), 1);
  assert.equal(await page.getByRole("button", { name: "회원 탈퇴" }).count(), 1);
  await page.getByRole("button", { name: "내 정보 수정" }).click();
  await page.getByRole("heading", { name: "계정 관리" }).waitFor();
  assert.equal(page.url().endsWith("/my/account"), true);
  assert.equal(await page.getByLabel("이름", { exact: true }).isEditable(), false);
  assert.equal(await page.getByLabel("이메일", { exact: true }).count(), 0);
  assert.equal(await page.getByLabel("관심 분야", { exact: true }).count(), 0);
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto(origin + "/#chat");
  await page.getByRole("heading", { name: "채팅" }).waitFor();
  await page.getByRole("button", { name: "채팅 상대" }).click();
  await page.waitForURL("**/#chat/42");
  await page.getByText("안녕하세요", { exact: true }).waitFor();
  assert.equal(await page.locator(".room-list").isVisible(), false);
  await page.getByLabel("대화 더보기").click();
  await page.getByRole("dialog", { name: "대화 관리" }).waitFor();
  assert.equal(await page.getByRole("button", { name: "대화 찜하기" }).count(), 1);
  await page.getByRole("dialog", { name: "대화 관리" }).getByLabel("닫기").click();
  await page.getByLabel("대화 목록으로 돌아가기").click();
  await page.waitForURL("**/#chat");
  assert.equal(await page.locator(".room-list").isVisible(), true);
  await page.setViewportSize({ width: 1440, height: 1000 });
  // Use mocked identity, never create or mutate production accounts.
  role = "instructor";
  await page.evaluate(() => {
    sessionStorage.setItem("classy_role", "instructor");
    sessionStorage.setItem(
      "classy_roles",
      JSON.stringify([{ role: "instructor" }]),
    );
  });
  await page.goto(origin+"/#upload");
  await page.reload();
  await page.getByRole("heading", { name: "강의 스튜디오" }).waitFor();
  const catalogRequestCountBeforeInstructorRedirect = lectureCatalogRequests;
  await page.goto(origin + "/#lectures");
  await page.getByRole("heading", { name: "강의 스튜디오" }).waitFor();
  assert.equal(
    page.url().endsWith("/#studio"),
    true,
  );
  assert.equal(
    lectureCatalogRequests,
    catalogRequestCountBeforeInstructorRedirect,
    "instructors must not request the public lecture catalog",
  );
  await page.goto(origin + "/#teacher-profile/99");
  await page.getByText("클래씨 운영자", { exact: true }).waitFor();
  assert.equal(await page.getByText("운영자", { exact: true }).count(), 1);
  assert.equal(
    await page.getByText("클래씨 운영자 계정입니다.", { exact: true }).count(),
    1,
  );
  assert.equal(
    await page.getByRole("tab", { name: "강의", exact: true }).count(),
    1,
  );
  assert.equal(await page.getByRole("tab", { name: "과외 정보" }).count(), 0);
  assert.equal(await page.getByRole("tab", { name: "과외 리뷰" }).count(), 0);
  assert.equal(await page.locator(".teacher-profile-sidebar").count(), 0);
  assert.equal(
    apiPaths.some((path) =>
      [
        "/tutoring/instructors/99/info/",
        "/tutoring/instructors/99/reviews/",
      ].includes(path),
    ),
    false,
  );
  await page.goto(origin + "/#upload");
  await page.getByRole("heading", { name: "강의 스튜디오" }).waitFor();
  await page.getByLabel("강의 제목").fill("임시 저장 제목");
  await page.reload();
  await page.getByLabel("강의 제목").waitFor();
  assert.equal(
    await page.getByLabel("강의 제목").inputValue(),
    "임시 저장 제목",
  );
  const video = await page.evaluate(async () => {
    const c = document.createElement("canvas");
    c.width = 320;
    c.height = 180;
    const ctx = c.getContext("2d");
    ctx.fillStyle = "#5f65d7";
    ctx.fillRect(0, 0, 320, 180);
    const stream = c.captureStream(10),
      rec = new MediaRecorder(stream, { mimeType: "video/webm" }),
      chunks = [];
    rec.ondataavailable = (e) => chunks.push(e.data);
    const stopped = new Promise((r) => (rec.onstop = r));
    rec.start();
    await new Promise((r) => setTimeout(r, 350));
    ctx.fillRect(0, 0, 320, 180);
    await new Promise((r) => setTimeout(r, 350));
    rec.stop();
    await stopped;
    stream.getTracks().forEach((t) => t.stop());
    return Array.from(new Uint8Array(await new Blob(chunks).arrayBuffer()));
  });
  await page.locator('input[type=file][accept="video/*"]').setInputFiles({
    name: "sample.webm",
    mimeType: "video/webm",
    buffer: Buffer.from(video),
  });
  await page.waitForFunction(
    () => document.querySelector("video")?.videoWidth > 0,
  );
  await page.getByAltText("선택한 썸네일").waitFor();
  assert.equal(
    await page
      .locator('input[type=file][accept="image/jpeg,image/png,image/webp"]')
      .evaluate((input) => input.files[0]?.name),
    "video-thumbnail.jpg",
  );
  assert.equal(await page.getByLabel("강의 소개").count(), 0);
  await page.getByRole("button", { name: "관련 과목 선택" }).click();
  const subjectPicker = page.getByRole("dialog", { name: "관련 과목 선택" });
  await subjectPicker.getByRole("button", { name: "미적분 I" }).click();
  await subjectPicker.getByRole("button", { name: "선택 완료" }).click();
  assert.equal(
    await page.getByRole("button", { name: "미적분 I 선택 취소" }).count(),
    1,
  );
  await page.evaluate(() => window.scrollTo(0, 0));
  await page.screenshot({
    path: "test-results/studio-desktop.png",
    fullPage: true,
  });
  await page.getByRole("button", { name: "강의 게시", exact: true }).click();
  await page.getByRole("heading", { name: "실제 형식의 강의" }).waitFor();
  const upload = writes.find((x) => x.path === "/lectures/write/");
  assert.match(upload.body, /name="subjects"\r\n\r\n36/);
  assert.match(upload.body, /name="thumbnail"/);
  assert.doesNotMatch(upload.body, /name="content"/);
  assert.equal(
    await page.evaluate(() => localStorage.getItem("classy_draft_1")),
    null,
  );
  for (const view of [
    "studio",
    "cash",
    "settlement",
    "verification",
    "account",
    "tutoring-manage",
    "support",
  ]) {
    await page.goto(origin+"/#" + view);
    await page.waitForTimeout(100);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth,
      ),
      false,
      view + " desktop overflow",
    );
  }
  settleableRevenue = 0;
  await page.goto(origin + "/#settlement");
  await page
    .getByRole("button", { name: "정산 신청", exact: true })
    .waitFor();
  assert.equal(
    await page
      .getByRole("button", { name: "정산 신청", exact: true })
      .isDisabled(),
    true,
  );
  await page.setViewportSize({ width: 390, height: 844 });
  for (const view of ["upload", "account", "tutoring-manage"]) {
    await page.goto(origin+"/#" + view);
    await page.waitForTimeout(100);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth,
      ),
      false,
      view + " mobile overflow",
    );
  }
  await page.goto(origin+"/#upload");
  await page.screenshot({
    path: "test-results/studio-mobile.png",
    fullPage: true,
  });
  await page.setViewportSize({ width: 1280, height: 960 });
  await page.evaluate(() => sessionStorage.clear());
  await page.goto(origin+"/#home");
  await page.reload();
  await page
    .getByRole("button", { name: "로그인", exact: true })
    .first()
    .click();
  await page.waitForURL("**/login");
  await page
    .getByRole("button", { name: "비밀번호 찾기", exact: true })
    .click();
  await page.waitForURL("**/password-reset");
  await page.getByLabel("휴대전화 번호", { exact: true }).fill("01012345678");
  await page
    .getByRole("button", { name: "인증번호 받기", exact: true })
    .click();
  await page.getByLabel("인증번호", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "인증 확인", exact: true }).click();
  await page.getByLabel("새 비밀번호", { exact: true }).fill("Newpass1!");
  await page.getByLabel("비밀번호 확인", { exact: true }).fill("Newpass1!");
  await page
    .getByRole("button", { name: "비밀번호 변경", exact: true })
    .click();
  await page
    .getByText("비밀번호를 변경했습니다. 새 비밀번호로 로그인해 주세요.")
    .waitFor();
  assert.equal(
    writes.find((x) => x.path === "/accounts/password-reset/confirm/").body
      .reset_token,
    "one-time-test-token",
  );
  await page.getByRole("button", { name: "회원가입", exact: true }).click();
  await page.waitForURL("**/signup");
  await page
    .getByRole("button", { name: "선생님으로 가입", exact: true })
    .click();
  await page
    .getByLabel("이메일", { exact: true })
    .fill("teacher@example.invalid");
  await page.getByLabel("이름", { exact: true }).fill("웹 선생님");
  await page
    .getByRole("button", { name: "인증번호 받기", exact: true })
    .click();
  await page.getByLabel("인증번호", { exact: true }).fill("123456");
  await page.getByRole("button", { name: "인증 확인", exact: true }).click();
  await page.getByLabel("비밀번호", { exact: true }).fill("TestPassword1!");
  await page.getByLabel("비밀번호 확인", { exact: true }).fill("TestPassword1!");
  await page.getByLabel("닉네임", { exact: true }).fill("웹 선생님");
  await page.getByLabel("생년월일", { exact: true }).fill("2000-01-01");
  await page.getByLabel("성별", { exact: true }).selectOption("여성");
  await page.getByLabel("활동 지역 시/도").selectOption("서울");
  await page.getByLabel("활동 지역 시·군·구").selectOption("강남구");
  await page.getByRole("button", { name: "관심 과목 선택" }).click();
  await page.getByRole("button", { name: "외국어" }).click();
  await page.getByRole("button", { name: "Python" }).click();
  await page.getByRole("button", { name: "선택 완료" }).click();
  await page.getByRole("button", { name: "학교", exact: true }).click();
  await page.getByLabel("학교 이름 검색").fill("테스트 대학교");
  await page.getByRole("option", { name: "테스트 대학교" }).click();
  await page.getByRole("button", { name: "선택 완료", exact: true }).click();
  await page.getByLabel("학과/전공", { exact: true }).selectOption("컴퓨터공학과");
  await page
    .getByLabel("입학연도 (학번)", { exact: true })
    .selectOption("2020");
  await page.getByLabel("한 줄 소개", { exact: true }).fill("성실하게 수업합니다.");
  await page.getByRole("checkbox").nth(0).check();
  await page.getByRole("checkbox").nth(1).check();
  await page.getByRole("checkbox").nth(2).check();
  await page.getByRole("button", { name: "회원가입", exact: true }).click();
  await page.getByRole("heading", { name: "웹 회원님, 반가워요." }).waitFor();
  const instructorSignup = writes.find(
    (x) => x.path === "/accounts/signup/instructor/",
  ).body;
  assert.equal(instructorSignup.instructorsubject, "[196]");
  assert.equal(instructorSignup.agreed_age, true);
  assert.equal(instructorSignup.agreed_terms, true);
  assert.equal(instructorSignup.agreed_privacy, true);
  assert.deepEqual(errors, []);
  console.log(
    "PASS guest lectures, SMS signup payload, draft restore, generated thumbnail and multipart upload, service routes, desktop/mobile layout",
  );
} finally {
  await browser.close();
}
