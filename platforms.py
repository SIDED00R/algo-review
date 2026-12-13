"""플랫폼 상수 — 레이어 어디서나 참조하는 순수 값만 둔다.

DB 레이어와 외부 클라이언트는 레이어 다이어그램에서 형제다. 이 값들을 `clients` 에 두면
`import db` 만 해도 `requests`·`bs4` 가 함께 로드되는 역의존이 생긴다.

플랫폼 화이트리스트도 여기 하나뿐이다 — 여러 곳에 두면 새 플랫폼을 붙일 때 한 곳만
고쳐 조용히 어긋난다.
"""

PLATFORMS = ("codeforces", "boj", "leetcode")

# 플랫폼 이름 — 화면(application_metadata 플랫폼 목록)과 LLM 프롬프트(리뷰·문제 질문)가 같이 쓴다.
PLATFORM_LABELS = {"boj": "백준", "codeforces": "Codeforces", "leetcode": "LeetCode"}


def normalize_platform(value: str, default: str = "boj") -> str:
    """소문자로 정규화한다. 화이트리스트 검증은 하지 않는다. 호출부마다 실패 방식이
    다르다(pydantic 은 ValueError, 라우터는 HTTPException 400)."""
    return (value or default).strip().lower()


def is_supported_platform(value: str) -> bool:
    return value in PLATFORMS


def build_unsupported_platform_error(value: str) -> ValueError:
    """플랫폼 분기의 else 가 던지는 예외. 분기가 2갈래 else 로 남으면 새 플랫폼이
    에러 없이 다른 플랫폼 경로로 처리되므로, 모든 분기는 이것으로 끝난다."""
    allowed = ", ".join(f"'{platform}'" for platform in PLATFORMS)
    return ValueError(f"지원하지 않는 플랫폼입니다: {value!r}. {allowed} 만 가능합니다.")
