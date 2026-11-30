import React, {
  createContext,
  useContext,
  useEffect,
  useRef,
  useState,
} from "react";
import {
  BookOpen,
  RefreshCw,
  LockKeyhole,
  LoaderCircle,
  ArrowRight,
  Check,
  Search,
  X,
  ChevronLeft,
} from "lucide-react";
import { api } from "./api";
import regions from "./regions.json";
export const Ctx = createContext();
export const money = (n) => Number(n || 0).toLocaleString("ko-KR");
/** 한국 시간 기준 날짜를 앱과 같은 yyyy.MM.dd 형식으로 표시한다. */
export const date = (d) => {
  if (!d) return "";
  const value = new Date(d);
  if (Number.isNaN(value.getTime())) return "";
  const parts = new Intl.DateTimeFormat("en-US", {
    timeZone: "Asia/Seoul",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).formatToParts(value);
  const values = Object.fromEntries(
    parts
      .filter(({ type }) => type !== "literal")
      .map(({ type, value: part }) => [type, part]),
  );
  return `${values.year}.${values.month}.${values.day}`;
};

/** 강의 조회·추천·댓글 수를 앱 목록과 같은 천/만 단위로 표시한다. */
export const formatLectureCount = (value) => {
  const count = Number(value) || 0;
  if (count >= 10000) {
    const result = count / 10000;
    return `${result === Math.trunc(result) ? result : result.toFixed(1)}만`;
  }
  if (count >= 1000) {
    const result = count / 1000;
    return `${result === Math.trunc(result) ? result : result.toFixed(1)}천`;
  }
  return String(count);
};

/** 강의 업로드 시각을 앱 목록과 같은 상대 시간으로 표시한다. */
export const formatLectureTimeAgo = (value) => {
  const createdAt = new Date(value);
  if (Number.isNaN(createdAt.valueOf())) return "";

  const minutes = Math.max(
    0,
    Math.floor((Date.now() - createdAt.valueOf()) / 60000),
  );
  if (minutes >= 525600) return `${Math.floor(minutes / 525600)}년 전`;
  if (minutes >= 43200) return `${Math.floor(minutes / 43200)}달 전`;
  if (minutes >= 1440) return `${Math.floor(minutes / 1440)}일 전`;
  if (minutes >= 60) return `${Math.floor(minutes / 60)}시간 전`;
  if (minutes > 0) return `${minutes}분 전`;
  return "방금 전";
};

/** 입력 필드 제목과 필수 여부를 함께 표시한다. */
export function FieldLabel({ children, required = false }) {
  return (
    <span className="form-field-label">
      {children}
      {required && (
        <span className="required-label" aria-hidden="true">
          필수
        </span>
      )}
    </span>
  );
}

/** 앱의 정산 계좌 등록 화면과 공유하는 은행 선택 목록이다. */
export const BANKS = [
  "국민은행",
  "신한은행",
  "우리은행",
  "IBK기업은행",
  "하나은행",
  "NH농협은행",
  "카카오뱅크",
  "토스뱅크",
  "케이뱅크",
  "씨티은행",
  "SC제일은행",
  "우체국",
  "새마을금고",
  "신협",
  "수협은행",
];

/** 강의 재생 시간(초)을 사람이 읽기 쉬운 분·초 형식으로 변환한다. */
export const formatVideoDuration = (seconds) => {
  const totalSeconds = Math.floor(Number(seconds));
  if (!Number.isFinite(totalSeconds) || totalSeconds <= 0) return "";

  const minutes = Math.floor(totalSeconds / 60);
  const remainingSeconds = totalSeconds % 60;

  if (minutes === 0) return `${remainingSeconds}초`;
  if (remainingSeconds === 0) return `${minutes}분`;
  return `${minutes}분 ${remainingSeconds}초`;
};

let schoolsRequest;

/** 앱과 같은 학교 목록을 필요할 때만 정적 자산에서 불러온다. */
function loadSchools() {
  schoolsRequest ??= fetch("/schools.json").then((response) => {
    if (!response.ok) throw new Error("학교 목록을 불러오지 못했습니다.");
    return response.json();
  });
  return schoolsRequest;
}

/** 학교명을 검색하고 확인할 때만 선택을 반영하는 회원가입용 모달이다. */
function SchoolSearchModal({ schools, initialSchool, onConfirm, onClose }) {
  const [query, setQuery] = useState("");
  const [selectedSchoolName, setSelectedSchoolName] = useState(initialSchool);
  const normalizedQuery = query.trim().toLocaleLowerCase("ko-KR");
  const filteredSchools = schools.filter((school) =>
    school.name.toLocaleLowerCase("ko-KR").includes(normalizedQuery),
  );

  return (
    <Modal title="학교 선택" onClose={onClose}>
      <div className="school-picker-search">
        <Search size={20} aria-hidden="true" />
        <input
          autoFocus
          type="search"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          placeholder="학교 이름을 검색해주세요."
          aria-label="학교 이름 검색"
        />
      </div>
      <div className="school-picker-results" role="listbox" aria-label="학교 검색 결과">
        {filteredSchools.length ? (
          filteredSchools.map((school) => {
            const selected = school.name === selectedSchoolName;
            return (
              <button
                type="button"
                key={school.name}
                className={selected ? "selected" : ""}
                role="option"
                aria-selected={selected}
                onClick={() => setSelectedSchoolName(school.name)}
              >
                <span>{school.name}</span>
                {selected && <Check size={20} aria-hidden="true" />}
              </button>
            );
          })
        ) : (
          <p className="school-picker-empty">
            검색 결과가 없습니다.\n찾으시는 학교가 없으면 문의해주세요.
          </p>
        )}
      </div>
      <div className="school-picker-actions">
        <Btn type="button" onClick={() => setSelectedSchoolName("")}>
          초기화
        </Btn>
        <Btn
          type="button"
          className="primary"
          disabled={!selectedSchoolName}
          onClick={() => onConfirm(selectedSchoolName)}
        >
          선택 완료
        </Btn>
      </div>
    </Modal>
  );
}

/** 학교 선택 뒤 해당 학교의 학과와 입학연도를 선택하도록 묶은 입력 필드다. */
export function AcademicFields({
  university = "",
  department = "",
  studentNumber = "",
  showRequiredLabel = false,
  schoolSearch = false,
  errors = {},
  onFieldChange,
}) {
  const [schools, setSchools] = useState([]);
  const [loadError, setLoadError] = useState("");
  const [isLoading, setIsLoading] = useState(true);
  const [selectedSchool, setSelectedSchool] = useState(null);
  const [selectedDepartment, setSelectedDepartment] = useState(department);
  const [isSchoolSearchOpen, setIsSchoolSearchOpen] = useState(false);

  useEffect(() => {
    let alive = true;
    loadSchools()
      .then((items) => {
        if (!alive) return;
        setSchools(items);
        const current = items.find((item) => item.name === university);
        setSelectedSchool(
          current ||
            (university
              ? {
                  name: university,
                  departments: department ? [department] : [],
                }
              : null),
        );
        setIsLoading(false);
      })
      .catch((error) => {
        if (!alive) return;
        setLoadError(error.message);
        setIsLoading(false);
      });
    return () => {
      alive = false;
    };
  }, [university, department]);

  const availableSchools =
    selectedSchool && !schools.some((school) => school.name === selectedSchool.name)
      ? [selectedSchool, ...schools]
      : schools;
  const departments = selectedSchool?.departments || [];
  const currentYear = new Date().getFullYear();
  const years = Array.from(
    { length: 100 },
    (_, index) => String(currentYear - index),
  );
  const selectedYear = String(studentNumber || "");
  const yearOptions = years.includes(selectedYear)
    ? years
    : [selectedYear, ...years].filter(Boolean);
  function selectSchool(schoolName) {
    const school = availableSchools.find((item) => item.name === schoolName);
    setSelectedSchool(school || null);
    setSelectedDepartment("");
    setIsSchoolSearchOpen(false);
    onFieldChange?.("university");
  }

  return (
    <>
      <label>
        <FieldLabel required={showRequiredLabel}>학교</FieldLabel>
        {schoolSearch ? (
          <>
            <button
              type="button"
              className={`school-picker-trigger${selectedSchool ? " selected" : ""}`}
              aria-label="학교"
              aria-haspopup="dialog"
              aria-expanded={isSchoolSearchOpen}
              disabled={isLoading || Boolean(loadError)}
              onClick={() => setIsSchoolSearchOpen(true)}
            >
              <span>
                {isLoading
                  ? "학교 목록을 불러오는 중입니다."
                  : selectedSchool?.name || "학교를 검색해주세요."}
              </span>
              <Search size={24} aria-hidden="true" />
            </button>
            <input type="hidden" name="university" value={selectedSchool?.name || ""} />
          </>
        ) : (
          <select
            name="university"
            value={selectedSchool?.name || ""}
            onChange={(event) => selectSchool(event.target.value)}
            required
          >
            <option value="" disabled>
              학교를 선택해주세요
            </option>
            {availableSchools.map((school) => (
              <option key={school.name} value={school.name}>
                {school.name}
              </option>
            ))}
          </select>
        )}
        {errors.university && <span className="error" role="alert">{errors.university}</span>}
      </label>
      {loadError && <p className="error">{loadError}</p>}
      <label>
        <FieldLabel required={showRequiredLabel}>학과/전공</FieldLabel>
        <select
          name="department"
          value={selectedDepartment}
          onChange={(event) => setSelectedDepartment(event.target.value)}
          disabled={!selectedSchool || departments.length === 0}
          required
        >
          <option value="" disabled>
            학과를 선택해주세요
          </option>
          {departments.map((name) => (
            <option key={name} value={name}>
              {name}
            </option>
          ))}
        </select>
        {errors.department && <span className="error" role="alert">{errors.department}</span>}
      </label>
      <label>
        <FieldLabel required={showRequiredLabel}>입학연도 (학번)</FieldLabel>
        <select name="student_number" defaultValue={selectedYear} required>
          <option value="" disabled>
            입학연도를 선택해주세요
          </option>
          {yearOptions.map((year) => (
            <option key={year} value={year}>
              {year}년
            </option>
          ))}
        </select>
        {errors.student_number && <span className="error" role="alert">{errors.student_number}</span>}
      </label>
      {schoolSearch && isSchoolSearchOpen && (
        <SchoolSearchModal
          schools={availableSchools}
          initialSchool={selectedSchool?.name || ""}
          onConfirm={selectSchool}
          onClose={() => setIsSchoolSearchOpen(false)}
        />
      )}
    </>
  );
}

/** 시/도와 시·군·구 목록에서만 지역을 선택하게 하는 공통 입력 필드다. */
export function RegionFields({
  label = "활동 지역",
  name = "region",
  value = "",
  required = false,
  showRequiredLabel = false,
  onChange,
  error,
  onFieldChange,
}) {
  const initial = regions.find(([, region]) => region === value)?.[1] || value;
  const [province, ...districtParts] = String(initial || "").split(" ");
  const initialDistrict = districtParts.join(" ");
  const [selectedProvince, setSelectedProvince] = useState(province || "");
  const [selectedDistrict, setSelectedDistrict] = useState(initialDistrict);
  const provinces = [...new Set(regions.map(([, region]) => region.split(" ")[0]))];
  const districts = regions
    .map(([, region]) => region.split(" "))
    .filter(([currentProvince]) => currentProvince === selectedProvince)
    .map((parts) => parts.slice(1).join(" "));
  const selectedRegion = [selectedProvince, selectedDistrict]
    .filter(Boolean)
    .join(" ");

  useEffect(() => {
    onChange?.(selectedRegion);
  }, [onChange, selectedRegion]);

  return (
    <label>
      <FieldLabel required={showRequiredLabel}>{label}</FieldLabel>
      <div className="selection-grid">
        <select
          aria-label={`${label} 시/도`}
          value={selectedProvince}
          onChange={(event) => {
            setSelectedProvince(event.target.value);
            setSelectedDistrict("");
            onFieldChange?.();
          }}
          required={required}
        >
          <option value="">시/도 선택</option>
          {provinces.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
        <select
          aria-label={`${label} 시·군·구`}
          value={selectedDistrict}
          onChange={(event) => { setSelectedDistrict(event.target.value); onFieldChange?.(); }}
          disabled={!selectedProvince}
          required={required}
        >
          <option value="">시·군·구 선택</option>
          {districts.map((item) => (
            <option key={item} value={item}>
              {item}
            </option>
          ))}
        </select>
      </div>
      <input name={name} type="hidden" value={selectedRegion} />
      {error && <span className="error" role="alert">{error}</span>}
    </label>
  );
}

export function useLoad(path, deps = [], { keepDataOnReload = false } = {}) {
  const [state, set] = useState({ loading: true, data: null, error: "" });
  const [version, bump] = useState(0);
  const reloading = useRef(false);
  useEffect(() => {
    const controller = new AbortController();
    const keepData = keepDataOnReload && reloading.current;
    reloading.current = false;
    set((current) =>
      keepData && current.data
        ? { ...current, loading: false, error: "" }
        : { loading: !!path, data: null, error: "" },
    );
    if (path)
      api(path, { signal: controller.signal })
        .then((data) => {
          if (!controller.signal.aborted)
            set({ data, loading: false, error: "" });
        })
        .catch((e) => {
          if (!controller.signal.aborted)
            set((current) =>
              keepData && current.data
                ? { ...current, loading: false, error: "" }
                : { data: null, loading: false, error: e.message },
            );
        });
    return () => controller.abort();
  }, [path, version, keepDataOnReload, ...deps]);
  return {
    ...state,
    reload: () => {
      reloading.current = true;
      bump((v) => v + 1);
    },
  };
}
export function Btn({ children, className = "", ...props }) {
  return (
    <button className={"btn " + className} {...props}>
      {children}
    </button>
  );
}

/**
 * 기본 Formfield 디자인을 따르는 재사용 파일 선택 필드다.
 *
 * [trailing]으로 용도별 아이콘이나 안내를 바꾸고, [accept]와 [multiple]로
 * 허용 형식과 다중 선택 여부를 지정한다.
 */
export function FilePicker({
  name,
  accept,
  multiple = false,
  disabled = false,
  onChange,
  placeholder = "파일을 선택해주세요.",
  trailing,
  inputRef,
  className = "",
  selectedFileNames = [],
  ...inputProps
}) {
  const selectedFileLabel = selectedFileNames.filter(Boolean).join(", ");

  return (
    <label
      className={`file-picker ${disabled ? "disabled" : ""} ${className}`.trim()}
    >
      <span className="file-picker-placeholder">
        {selectedFileLabel || placeholder}
      </span>
      {trailing && <span className="file-picker-trailing">{trailing}</span>}
      <input
        {...inputProps}
        ref={inputRef}
        type="file"
        name={name}
        accept={accept}
        multiple={multiple}
        disabled={disabled}
        onChange={onChange}
      />
    </label>
  );
}

/** 모바일 전용 목록 복귀 CTA를 모든 전용 상세·작성 화면에서 공유한다. */
export function MobileBackAction({ children, className = "", ...props }) {
  return (
    <Btn className={`mobile-page-action mobile-back-action ${className}`} {...props}>
      <ChevronLeft size={16} aria-hidden="true" />
      {children}
    </Btn>
  );
}
export function Empty({
  title = "아직 등록된 내용이 없어요",
  text = "새로운 소식이 생기면 이곳에서 확인할 수 있어요.",
  icon: Icon = BookOpen,
  children,
}) {
  return (
    <div className="empty">
      <div className="empty-icon">
        <Icon size={26} />
      </div>
      <h3>{title}</h3>
      <p>{text}</p>
      {children}
    </div>
  );
}
export function State({ resource, children }) {
  if (resource.loading)
    return (
      <div className="loading" role="status">
        <LoaderCircle className="spin" />
        불러오는 중이에요
      </div>
    );
  if (resource.error)
    return (
      <Empty icon={RefreshCw} title="불러오지 못했어요" text={resource.error}>
        <Btn onClick={resource.reload}>다시 시도</Btn>
      </Empty>
    );
  return children;
}
export function Gate({ children }) {
  const { user, login } = useContext(Ctx);
  return user ? (
    children
  ) : (
    <Empty
      icon={LockKeyhole}
      title="로그인/회원가입이 필요한 기능이에요"
      text="Classy 앱에서 사용하던 계정으로 로그인하면 선생님, 강의와 대화를 그대로 만날 수 있어요."
    >
      <Btn className="primary" onClick={login}>
        로그인/회원가입 하러가기 <ArrowRight size={16} />
      </Btn>
    </Empty>
  );
}
export function Modal({
  title,
  onClose,
  children,
  wide = false,
  className = "",
  scrollable = false,
  style,
}) {
  const { toast } = useContext(Ctx);
  const ref = useRef();
  useEffect(() => {
    ref.current.showModal();
    return () => ref.current?.close();
  }, []);
  const content = (
    <>
      <div className="modal-head">
        <h2>{title}</h2>
        <button className="icon-button" aria-label="닫기" onClick={onClose}>
          <X />
        </button>
      </div>
      {toast && (
        <p className="dialog-notice" role="status">
          {toast}
        </p>
      )}
      {children}
    </>
  );
  const surfaceClassName = [wide && "wide", className]
    .filter(Boolean)
    .join(" ");
  return (
    <dialog
      ref={ref}
      className={surfaceClassName}
      style={style}
      onCancel={(event) => {
        if (event.target !== ref.current) return;
        event.preventDefault();
        onClose();
      }}
      onClick={(e) => {
        if (e.target === ref.current) onClose();
      }}
    >
      {scrollable ? <div className="modal-scroll">{content}</div> : content}
    </dialog>
  );
}

/**
 * 신고하기 다이얼로그를 기준으로 만든 재사용 가능한 콘텐츠 모달입니다.
 *
 * [scrollable], [width], [height], [maxWidth], [maxHeight]로 화면별
 * 스크롤 및 크기를 조정할 수 있습니다.
 */
export function CustomModal({
  title,
  onClose,
  children,
  className = "",
  scrollable = true,
  width = "min(440px, calc(100dvw - 24px))",
  height = "fit-content",
  maxWidth = "calc(100dvw - 24px)",
  maxHeight = "calc(100dvh - 24px)",
  style = {},
}) {
  return (
    <Modal
      title={title}
      onClose={onClose}
      className={["custom-modal", className].filter(Boolean).join(" ")}
      scrollable={scrollable}
      style={{ width, height, maxWidth, maxHeight, ...style }}
    >
      {children}
    </Modal>
  );
}

export function ConfirmDialog({
  title,
  description,
  onCancel,
  onConfirm,
  cancelLabel = "취소",
  confirmLabel = "확인",
  busy = false,
}) {
  return (
    <Modal title={title} onClose={onCancel} className="confirm-dialog">
      <p className="confirm-dialog-description">{description}</p>
      <div className="confirm-dialog-actions">
        <Btn disabled={busy} onClick={onCancel}>
          {cancelLabel}
        </Btn>
        <Btn className="primary" disabled={busy} onClick={onConfirm}>
          {busy ? "처리 중…" : confirmLabel}
        </Btn>
      </div>
    </Modal>
  );
}
export function Subjects({ values = [] }) {
  const { subjects } = useContext(Ctx);
  return (
    <div className="tags">
      {(Array.isArray(values) ? values : []).slice(0, 4).map((s, i) => (
        <span key={i}>
          {typeof s === "object"
            ? s.label || s.name
            : typeof s === "string" && !/^\d+$/.test(s)
              ? s
              : subjects.find((x) => x.number === Number(s))?.name ||
                "과목 " + s}
        </span>
      ))}
    </div>
  );
}
