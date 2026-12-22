"""라우터 공용 요청 검증 — 플랫폼·언어·문제 번호·코드 길이를 400 으로, LLM 설정 누락을 500 으로 바꾼다."""

from fastapi import HTTPException

import clients as api_client
from config import settings
from platforms import build_unsupported_platform_error
from routes.api_schemas import MAX_CODE_LENGTH, validate_platform


def require_openai_key(suffix: str = "") -> None:
    """LLM 을 쓰는 라우터의 공통 전제. 설정 누락은 서버 문제라 500 이다."""
    if not settings.openai_api_key:
        raise HTTPException(status_code=500, detail="OPENAI_API_KEY가 설정되지 않았습니다." + suffix)


def require_platform(value: str) -> str:
    """플랫폼 문자열을 검증해 400 으로 바꾼다.

    validate_platform 은 pydantic 검증용이라 ValueError 를 던진다.
    """
    try:
        return validate_platform(value)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None


def build_unsupported_platform_response(platform: str) -> HTTPException:
    """라우터 플랫폼 분기의 else. require_platform 을 통과한 값이 분기에 없으면 400 이다."""
    return HTTPException(status_code=400, detail=str(build_unsupported_platform_error(platform)))


def require_reviewable_code(code: str) -> str:
    """LLM 에 넘길 코드의 길이 상한. 저장된 코드를 리뷰하는 경로가 공유한다.

    `ReviewRequest` 는 pydantic 이 요청 본문에서 막지만, 가져오기로 들어온 코드는 그
    검증을 거치지 않는다(`/api/import*` 는 크롤링·API 결과를 그대로 저장한다).
    `analyzer.analyze_code` 는 문제 본문만 자르고 코드는 자르지 않는다.
    """
    if len(code or "") > MAX_CODE_LENGTH:
        raise HTTPException(
            status_code=400,
            detail=f"코드가 {MAX_CODE_LENGTH:,}자를 넘어 리뷰할 수 없습니다. 리뷰 탭에서 핵심 부분만 붙여 넣어 주세요.",
        )
    return code


def require_language(language: str) -> str:
    """제출 언어를 강제한다. 사용자가 폼에서 언어를 고르는 세 엔드포인트
    (/api/review, /api/review/pending, /api/push-review)가 이 규칙을 공유한다.

    언어를 모르면 확장자가 `.txt` 가 된다. rereview 는 파일명을 재현하지 못해
    재업로드를 거부한다.

    `/api/review-imported` 는 부르지 않는다 — 그 경로의 language 는 가져오기 원본에서
    오므로 요청자가 고칠 수단이 없다.
    """
    value = (language or "").strip()
    if not value:
        raise HTTPException(status_code=400, detail="언어를 선택해주세요. 파일 확장자를 정하는 데 필요합니다.")
    return value


def require_problem_reference(platform: str, problem_reference: str | None) -> str:
    """저장소 경로·URL 에 쓸 문제 번호를 플랫폼 형식으로 검증한다.

    통과시키면 `get_problem_url` 이 던지는 ValueError 가 라우터를 그대로 빠져나가
    500 "서버 내부 오류" 가 된다.
    """
    reference = str(problem_reference or "").strip()
    if platform == "boj":
        if not reference.isdigit():
            raise HTTPException(status_code=400, detail="BOJ 문제 번호는 숫자여야 합니다.")
        return reference
    if platform == "codeforces":
        try:
            contest_id, index = api_client.normalize_codeforces_problem_reference(reference)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from None
        return f"{contest_id}{index}"
    if platform == "leetcode":
        try:
            return api_client.normalize_leetcode_problem_reference(reference)
        except ValueError as e:
            raise HTTPException(status_code=400, detail=str(e)) from None
    raise build_unsupported_platform_response(platform)
