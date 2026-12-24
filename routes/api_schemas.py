import re

from pydantic import BaseModel, Field, field_validator

from definitions.platforms import build_unsupported_platform_error, is_supported_platform, normalize_platform
from llm.problem_tutor import HINT_STEPS

MAX_CODE_CHARACTERS = 50_000
_MAX_STATEMENT_CHARACTERS = 100_000
# 저장소 경로 세그먼트·커밋 메시지·README 머리로 나가는 값의 상한.
_MAX_TITLE_CHARACTERS = 200
_MAX_TAG_COUNT = 30
_MAX_TAG_CHARACTERS = 100
_MAX_URL_CHARACTERS = 500
_MAX_SOLVE_SECONDS = 24 * 3600
MAX_NOTE_CHARACTERS = 5_000
_MAX_QUESTION_CHARACTERS = 2_000
MAX_ANSWER_CHARACTERS = 20_000
MAX_ASK_TURN_COUNT = 5

# 가져올 제출 수 선택지 — 화면의 선택지와 서버 상한이 이 값 하나를 쓴다.
CODEFORCES_IMPORT_COUNTS = (100, 200, 500, 1000)
CODEFORCES_IMPORT_DEFAULT = 200
# LeetCode 는 제출마다 코드 조회 1회라 상한을 낮게 둔다.
LEETCODE_IMPORT_COUNTS = (20, 50, 100)
LEETCODE_IMPORT_DEFAULT = 20


def _validate_code_length(value: str) -> str:
    """제출 코드 길이 상한. 리뷰 요청과 저장소 push 요청이 같은 상한을 쓴다."""
    if len(value) > MAX_CODE_CHARACTERS:
        raise ValueError(f"코드는 {MAX_CODE_CHARACTERS:,}자를 초과할 수 없습니다.")
    return value


def _validate_statement_length(value: str | None) -> str | None:
    """문제 본문 길이 상한. 프롬프트와 저장소 README 양쪽으로 흘러간다."""
    if value is not None and len(value) > _MAX_STATEMENT_CHARACTERS:
        raise ValueError(f"문제 설명은 {_MAX_STATEMENT_CHARACTERS:,}자를 초과할 수 없습니다.")
    return value


def _clear_blank_statement(value: str | None) -> str | None:
    """공백뿐인 본문을 빈 문자열로 바꾼다.

    그대로 두면 본문이 있는 것으로 판정돼 README 보호(502)와 저장된 본문 폴백을 건너뛰고,
    저장되면 이후 회차의 폴백까지 가린다.
    """
    if value is not None and not value.strip():
        return ""
    return value


def validate_platform(value: str) -> str:
    """플랫폼 문자열을 정규화·검증한다. 지원하지 않으면 ValueError.

    pydantic validator 가 직접 쓰는 형태다. 라우터는 이것을 감싸 400 으로 바꾸는
    `routes.request_validation.require_platform` 을 쓴다.
    """
    platform = normalize_platform(value)
    if not is_supported_platform(platform):
        raise build_unsupported_platform_error(platform)
    return platform


class ReviewRequest(BaseModel):
    platform: str = "boj"
    # gt=0 — 프론트의 `if (!problemId)` 가드는 문자열 "0" 을 통과시키므로(!"0" === false)
    # 이 하한이 없으면 problem_id=0 이 서버까지 도달해 "문제 0" 리뷰 행이 저장된다.
    problem_id: int | None = Field(default=None, gt=0)
    problem_reference: str | None = None
    problem_statement: str | None = None
    code: str
    # 저장소 파일 확장자에 쓰인다 — 나중에 재업로드할 때 같은 파일명을 재현하려면 기록해 두어야 한다.
    language: str = ""
    # 문제 뷰어에서 잰 풀이 시간(초). 재지 않았으면 0 이다.
    solve_seconds: int = 0

    @field_validator("solve_seconds")
    @classmethod
    def clamp_solve_seconds(cls, value: int) -> int:
        # 부가 정보라 벗어난 값으로 리뷰를 막지 않고 하루 안으로 자른다.
        return max(0, min(value, _MAX_SOLVE_SECONDS))

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value):
        return validate_platform(value)

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)

    @field_validator("problem_statement")
    @classmethod
    def check_statement_length(cls, value: str | None) -> str | None:
        return _validate_statement_length(value)

    @field_validator("problem_statement")
    @classmethod
    def treat_blank_statement_as_missing(cls, value: str | None) -> str | None:
        return _clear_blank_statement(value)


class GithubImportRequest(BaseModel):
    repository: str
    token: str | None = None
    # 이 계정을 자동 가져오기에 등록한다. 아래 두 요청도 같다.
    is_automatic: bool = False

    @field_validator("repository")
    @classmethod
    def validate_repository_format(cls, value: str) -> str:
        repository = (value or "").strip()
        if not repository or "/" not in repository:
            raise ValueError("저장소를 owner/repo 형식으로 입력해주세요.")
        return repository


class CodeforcesImportRequest(BaseModel):
    handle: str
    count: int = CODEFORCES_IMPORT_DEFAULT
    api_key: str | None = None
    api_secret: str | None = None
    github_repository: str | None = None
    github_token: str | None = None
    is_automatic: bool = False

    @field_validator("handle")
    @classmethod
    def require_handle(cls, value: str) -> str:
        handle = (value or "").strip()
        if not handle:
            raise ValueError("Codeforces handle을 입력해주세요.")
        return handle

    @field_validator("count")
    @classmethod
    def clamp_count(cls, value: int) -> int:
        return max(1, min(value, max(CODEFORCES_IMPORT_COUNTS)))


class LeetcodeImportRequest(BaseModel):
    username: str
    count: int = LEETCODE_IMPORT_DEFAULT
    # 브라우저 쿠키 LEETCODE_SESSION. 비우면 서버 설정값을, 그것도 없으면 공개 API(코드 없음)를 쓴다.
    session: str | None = None
    github_repository: str | None = None
    github_token: str | None = None
    is_automatic: bool = False

    @field_validator("username")
    @classmethod
    def require_username(cls, value: str) -> str:
        username = (value or "").strip()
        if not username:
            raise ValueError("LeetCode 사용자 이름을 입력해주세요.")
        return username

    @field_validator("count")
    @classmethod
    def clamp_count(cls, value: int) -> int:
        return max(1, min(value, max(LEETCODE_IMPORT_COUNTS)))


class SetRepositoryRequest(BaseModel):
    repository: str

    @field_validator("repository")
    @classmethod
    def validate_repository_format(cls, value: str) -> str:
        repository = (value or "").strip()
        if not repository or "/" not in repository:
            raise ValueError("저장소를 owner/repo 형식으로 입력해주세요.")
        return repository


class PushReviewRequest(BaseModel):
    platform: str
    problem_reference: str
    title: str
    tier_name: str
    tags: list[str] = Field(default_factory=list)
    code: str
    language: str = ""
    url: str = ""
    description: str = ""
    input_description: str = ""
    output_description: str = ""

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value):
        return validate_platform(value)

    @field_validator("problem_reference", "title", "code")
    @classmethod
    def require_text_fields(cls, value: str) -> str:
        text = (value or "").strip()
        if not text:
            raise ValueError("필수 입력값이 비어 있습니다.")
        return text

    # /api/push-review 는 값이 그대로 저장소에 커밋된다 — 리뷰 경로와 같은 상한을 둔다.
    # 여기에만 상한이 없으면 50,000자 게이트가 이 경로로 우회된다.
    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)

    # title·tier_name 은 저장소 **경로 세그먼트**가 되고, tags·url 은 README 본문이 된다.
    # 상한이 없으면 요청 1건으로 수 MB 파일을 커밋하거나 경로 길이 한계를 넘길 수 있다.
    @field_validator("title", "tier_name", "language")
    @classmethod
    def limit_short_text_fields(cls, value: str) -> str:
        if len(value or "") > _MAX_TITLE_CHARACTERS:
            raise ValueError(f"{_MAX_TITLE_CHARACTERS}자를 초과할 수 없습니다.")
        return value

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: str) -> str:
        url = (value or "").strip()
        if not url:
            return url
        if len(url) > _MAX_URL_CHARACTERS:
            raise ValueError(f"URL 은 {_MAX_URL_CHARACTERS}자를 초과할 수 없습니다.")
        # README 의 링크가 되는 값이다 — 프론트 getProblemUrl 과 같은 허용목록을 쓴다.
        if not re.match(r"^https?://", url, re.I):
            raise ValueError("문제 링크는 http(s) 주소여야 합니다.")
        return url

    @field_validator("tags")
    @classmethod
    def validate_tags(cls, value: list[str]) -> list[str]:
        tags = value or []
        if len(tags) > _MAX_TAG_COUNT:
            raise ValueError(f"태그는 {_MAX_TAG_COUNT}개를 초과할 수 없습니다.")
        for tag in tags:
            if len(tag) > _MAX_TAG_CHARACTERS:
                raise ValueError(f"태그는 {_MAX_TAG_CHARACTERS}자를 초과할 수 없습니다.")
        return tags

    @field_validator("description", "input_description", "output_description")
    @classmethod
    def check_statement_length(cls, value: str) -> str:
        return _validate_statement_length(value)

    @field_validator("description", "input_description", "output_description")
    @classmethod
    def treat_blank_statement_as_missing(cls, value: str) -> str:
        return _clear_blank_statement(value)


class ExecuteRequest(BaseModel):
    code: str
    language: str = "python3"
    stdin: str = ""
    timeout_seconds: int = 5

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)

    @field_validator("stdin")
    @classmethod
    def check_stdin_length(cls, value: str) -> str:
        if len(value) > 10_000:
            raise ValueError("입력은 10,000자를 초과할 수 없습니다.")
        return value

    @field_validator("timeout_seconds")
    @classmethod
    def clamp_timeout_seconds(cls, value: int) -> int:
        return max(1, min(value, 10))


class LeetcodeRunRequest(BaseModel):
    """뷰어 '예제 실행'(LeetCode 채점기). cases 는 케이스별 입력 문자열(인자 한 줄씩)이다."""

    problem_reference: str
    language: str = "python3"
    code: str
    cases: list[str] = Field(default_factory=list, max_length=20)

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)

    @field_validator("cases")
    @classmethod
    def check_cases_length(cls, value: list[str]) -> list[str]:
        if sum(len(case) for case in value) > 10_000:
            raise ValueError("입력은 합쳐서 10,000자를 초과할 수 없습니다.")
        return value


class LeetcodeSubmitRequest(BaseModel):
    """뷰어 'LeetCode 에 제출'. 계정의 제출 목록에 기록이 남는다."""

    problem_reference: str
    language: str = "python3"
    code: str

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)


class DraftSaveRequest(BaseModel):
    """에디터 임시 저장 요청. 코드가 비면 저장 대신 그 임시 저장본을 지운다(db.save_draft)."""

    code: str
    # 복원할 때 되돌릴 언어 선택 값이다 — select 의 option value 라 짧다.
    language: str = Field(default="", max_length=50)
    # 임시 저장 목록에 보일 문제 제목과 난이도 이름이다.
    title: str = Field(default="", max_length=_MAX_TITLE_CHARACTERS)
    tier_name: str = Field(default="", max_length=50)
    # 코드 리뷰 탭의 플랫폼과 문제 번호 칸 '{platform}:{입력값}'. 입력값은 문제 주소일 수 있다.
    problem_input: str = Field(default="", max_length=_MAX_URL_CHARACTERS)

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)


class SavedProblemRequest(BaseModel):
    """'나중에 풀기'에 담을 문제. 화면이 이미 그린 행의 값이다."""

    platform: str
    problem_reference: str = Field(min_length=1, max_length=100)
    problem_id: int = 0
    title: str = Field(min_length=1, max_length=_MAX_TITLE_CHARACTERS)
    tier_name: str = Field(default="", max_length=50)

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value):
        return validate_platform(value)


class RecommendationFeedbackRequest(BaseModel):
    """추천받은 문제에 남기는 반응. 반응 값은 라우터가 400 으로 막는다."""

    platform: str
    problem_reference: str = Field(min_length=1, max_length=100)
    feedback: str = Field(max_length=20)

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value):
        return validate_platform(value)


class ProblemMarkRequest(BaseModel):
    """메모와 즐겨찾기. 보내지 않은 값은 그대로 둔다."""

    note: str | None = Field(default=None, max_length=MAX_NOTE_CHARACTERS)
    is_favorite: bool | None = None


class LanguageSolutionSaveRequest(BaseModel):
    """언어별 풀이 저장 요청. 언어 값과 빈 코드는 라우터가 400 으로 막는다."""

    # 인앱 실행 언어 값(select 의 option value)이라 짧다.
    language: str = Field(max_length=50)
    code: str

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)


class ProblemAskTurn(BaseModel):
    """앞선 질문 한 번과 그 답. 서버는 대화를 저장하지 않아 뷰어가 매번 보낸다."""

    question: str = Field(max_length=_MAX_QUESTION_CHARACTERS)
    answer: str = Field(max_length=MAX_ANSWER_CHARACTERS)


class ProblemAskRequest(BaseModel):
    """문제 뷰어의 질문. 본문은 뷰어가 이미 받아 그린 번역본이다 — 서버가 다시 긁지 않는다."""

    platform: str
    problem_reference: str = Field(min_length=1, max_length=100)
    title: str = Field(default="", max_length=_MAX_TITLE_CHARACTERS)
    statement: str = ""
    question: str = Field(max_length=_MAX_QUESTION_CHARACTERS)
    code: str = ""
    history: list[ProblemAskTurn] = Field(default_factory=list, max_length=MAX_ASK_TURN_COUNT)

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value):
        return validate_platform(value)

    @field_validator("question")
    @classmethod
    def require_question(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("질문을 입력해주세요.")
        return value.strip()

    @field_validator("statement")
    @classmethod
    def check_statement_length(cls, value: str) -> str:
        return _validate_statement_length(value)

    @field_validator("code")
    @classmethod
    def check_code_length(cls, value: str) -> str:
        return _validate_code_length(value)


class ProblemHintRequest(BaseModel):
    """단계별 힌트 한 단계. 본문은 질문과 같이 뷰어가 이미 받아 그린 것이다."""

    platform: str
    problem_reference: str = Field(min_length=1, max_length=100)
    title: str = Field(default="", max_length=_MAX_TITLE_CHARACTERS)
    statement: str = ""
    step: int = Field(ge=1, le=len(HINT_STEPS))

    @field_validator("platform")
    @classmethod
    def _validate_platform(cls, value):
        return validate_platform(value)

    @field_validator("statement")
    @classmethod
    def check_statement_length(cls, value: str) -> str:
        return _validate_statement_length(value)


class ReviewResponse(BaseModel):
    # 저장된 회차의 id. 응답을 검증한 뒤 저장하므로 만들 때는 비어 있다.
    id: int | None = None
    problem_id: int
    platform: str
    problem_reference: str
    problem_url: str
    title: str
    tier: int
    tier_name: str
    tags: list[str]
    efficiency: str
    complexity: str
    space_complexity: str
    better_algorithm: str | None
    feedback: str
    strengths: list[str]
    weaknesses: list[str]
