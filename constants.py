"""플랫폼·티어 상수 — 레이어 어디서나 참조하는 순수 값만 둔다.

DB 레이어와 외부 클라이언트는 레이어 다이어그램에서 형제다. 이 값들을 `clients` 에 두면
`import db` 만 해도 `requests`·`bs4` 가 함께 로드되는 역의존이 생긴다.

플랫폼 화이트리스트도 여기 하나뿐이다 — 여러 곳에 두면 새 플랫폼을 붙일 때 한 곳만
고쳐 조용히 어긋난다.
"""

PLATFORMS = ("codeforces", "boj", "leetcode")

# 플랫폼 이름 — 화면(app_meta 플랫폼 목록)과 LLM 프롬프트(리뷰·문제 질문)가 같이 쓴다.
PLATFORM_LABELS = {"boj": "백준", "codeforces": "Codeforces", "leetcode": "LeetCode"}

# LeetCode 난이도. reviews.tier 에 1~3 으로 저장하고 tier_name 은 아래 라벨을 쓴다.
LC_DIFFICULTY_NAMES = {1: "Easy", 2: "Medium", 3: "Hard"}


def lc_difficulty_label(tier: int) -> str:
    """저장·파싱되는 LeetCode 난이도 표준 라벨: 'LeetCode Easy'. 범위 밖은 'LeetCode Unrated'."""
    return f"LeetCode {LC_DIFFICULTY_NAMES.get(tier, 'Unrated')}"


# 백준(solved.ac) 티어 그룹 — 그룹마다 5단계, 1(Bronze V)부터 30(Ruby I)까지.
# (key, 영문 이름, 한글 이름, 약칭 글자). key 는 화면의 배지 색 클래스(tier-<key>)이기도 하다.
TIER_GROUPS = (
    ("bronze", "Bronze", "브론즈", "B"),
    ("silver", "Silver", "실버", "S"),
    ("gold", "Gold", "골드", "G"),
    ("platinum", "Platinum", "플래티넘", "P"),
    ("diamond", "Diamond", "다이아몬드", "D"),
    ("ruby", "Ruby", "루비", "R"),
)
TIER_STEPS = ("V", "IV", "III", "II", "I")

# 저장·파싱되는 표준 이름("Gold IV"). reviews.tier_name 과 solved.ac 응답 해석이 이 표를 쓴다.
TIER_NAMES = {0: "Unrated"} | {
    g * len(TIER_STEPS) + s + 1: f"{name} {step}"
    for g, (_, name, _, _) in enumerate(TIER_GROUPS)
    for s, step in enumerate(TIER_STEPS)
}

# Codeforces 레이팅 등급 — (key, 이름, 하한). 상한은 다음 등급 하한 - 1. key 는 배지 색 클래스(cf-<key>)다.
CF_RANKS = (
    ("newbie", "Newbie", 0),
    ("pupil", "Pupil", 1200),
    ("specialist", "Specialist", 1400),
    ("expert", "Expert", 1600),
    ("candidate-master", "Candidate Master", 1900),
    ("master", "Master", 2100),
    ("grandmaster", "Grandmaster", 2400),
)

# 코드 리뷰 폼의 제출 언어 — (값, 표시 이름, 에디터 모드). 값은 리뷰 기록에 저장되고 GitHub 파일 확장자
# (clients.utils.get_file_extension)를 정한다. 에디터 모드는 CodeMirror 의 mode 이름이다.
REVIEW_LANGUAGES = (
    ("GNU C++17", "C++ (GNU C++17)", "text/x-c++src"),
    ("Python 3", "Python 3", "python"),
    ("PyPy3", "PyPy3", "python"),
    ("Java", "Java", "text/x-java"),
    ("Kotlin", "Kotlin", "text/x-kotlin"),
    ("C", "C", "text/x-csrc"),
    ("C#", "C#", "text/x-csharp"),
    ("Rust", "Rust", "rust"),
    ("Go", "Go", "go"),
    ("JavaScript", "JavaScript", "javascript"),
    ("TypeScript", "TypeScript", "application/typescript"),
    ("Swift", "Swift", "swift"),
    ("Ruby", "Ruby", "ruby"),
    ("MySQL", "MySQL (SQL)", "text/x-mysql"),
)
DEFAULT_REVIEW_LANGUAGE = "Python 3"

# 인앱 실행 언어(문제 풀기·코드 연습장) — (값, 표시 이름, 에디터 모드, 리뷰 언어 값, SQL 전용).
# 값은 실행기(algo-executor)와 LeetCode 채점이 받는 키다. SQL 은 LeetCode SQL 문제에서만 고를 수 있다.
RUN_LANGUAGES = (
    ("python3", "Python 3", "python", "Python 3", False),
    ("cpp", "C++ (GNU C++17)", "text/x-c++src", "GNU C++17", False),
    ("mysql", "MySQL", "text/x-mysql", "MySQL", True),
)

# 효율 판정 이름 — 화면(app_meta)과 GitHub README(routes.helpers)가 같이 쓴다.
EFFICIENCY_LABELS = {"good": "효율적", "ok": "보통", "poor": "비효율적"}


def normalize_platform(value: str, default: str = "boj") -> str:
    """소문자로 정규화한다. 화이트리스트 검증은 하지 않는다. 호출부마다 실패 방식이
    다르다(pydantic 은 ValueError, 라우터는 HTTPException 400)."""
    return (value or default).strip().lower()


def is_supported_platform(value: str) -> bool:
    return value in PLATFORMS


def unsupported_platform(value: str) -> ValueError:
    """플랫폼 분기의 else 가 던지는 예외. 분기가 2갈래 else 로 남으면 새 플랫폼이
    에러 없이 다른 플랫폼 경로로 처리되므로, 모든 분기는 이것으로 끝난다."""
    allowed = ", ".join(f"'{p}'" for p in PLATFORMS)
    return ValueError(f"지원하지 않는 플랫폼입니다: {value!r}. {allowed} 만 가능합니다.")
