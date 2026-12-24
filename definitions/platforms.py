"""플랫폼 목록과 이름, 이름의 정규화와 검사."""

PLATFORMS = ("codeforces", "boj", "leetcode")

# 플랫폼 이름 — 화면(application_metadata 플랫폼 목록)과 LLM 프롬프트(리뷰·문제 질문)가 같이 쓴다.
PLATFORM_LABELS = {"boj": "백준", "codeforces": "Codeforces", "leetcode": "LeetCode"}


def normalize_platform(value: str, default: str = "boj") -> str:
    """소문자로 정규화한다. 화이트리스트 검증은 하지 않는다.

    호출부마다 실패 방식이 다르다(pydantic 은 ValueError, 라우터는 HTTPException 400).
    """
    return (value or default).strip().lower()


def is_supported_platform(value: str) -> bool:
    """지원하는 플랫폼인지 본다. 정규화한 이름을 받는다."""
    return value in PLATFORMS


def build_unsupported_platform_error(value: str) -> ValueError:
    """플랫폼마다 할 일이 다른 분기의 else 가 던질 예외를 만든다.

    이것으로 끝내지 않으면 새 플랫폼이 에러 없이 다른 플랫폼 경로로 처리된다.
    """
    allowed = ", ".join(f"'{platform}'" for platform in PLATFORMS)
    return ValueError(f"지원하지 않는 플랫폼입니다: {value!r}. {allowed} 만 가능합니다.")
