"""문제 식별자를 문제 메타와 본문으로 바꾼다."""

import logging

import requests
from fastapi import HTTPException

import clients as api_client
import db
from definitions.platforms import build_unsupported_platform_error
from routes.request_validation import build_unsupported_platform_response, require_problem_reference

logger = logging.getLogger("uvicorn.error")

# solved.ac 조회가 실패했을 때 쓰는 자리표시 제목. BOJ 문제의 실제 제목이 이 형태가 될 수
# 없으므로, 나중에 그 행을 캐시로 읽었을 때 "아직 해석되지 않은 메타" 임을 알아볼 수 있다.
_UNRESOLVED_TITLE = "문제 {}"

# 문제 메타를 외부 API 에서 problem_reference 로 바로 읽는 플랫폼: (clients 함수 이름, 빈 입력 안내, 라벨).
# 함수는 호출 시점에 이름으로 찾는다 — 테스트가 clients 의 함수를 대역으로 바꾼다.
_REMOTE_LOOKUPS = {
    "codeforces": (
        "get_codeforces_problem_information",
        "Codeforces 문제 번호를 입력하세요. 예: 4A 또는 4/A",
        "Codeforces",
    ),
    "leetcode": (
        "get_leetcode_problem_information",
        "LeetCode 문제 번호·slug·URL 을 입력하세요. 예: 175 또는 two-sum",
        "LeetCode",
    ),
}

# clients 의 본문 수집 함수는 예외 대신 아래 접두사로 시작하는 실패 문자열을 반환한다.
_SCRAPE_FAILURE_PREFIXES = (
    "크롤링 실패",
    "문제 설명을 가져올 수 없습니다",
    "문제 설명 자동 수집에 실패했습니다",
)


def _build_unresolved_problem_information(problem_id: int) -> dict:
    """solved.ac 조회가 실패해도 리뷰를 진행하려고 쓰는 자리표시 메타를 만든다.

    저장되면 다음 조회의 캐시가 되므로 `_is_unresolved_problem_information` 이 알아볼 제목을 쓴다.
    """
    return {
        "id": problem_id,
        "platform": "boj",
        "problem_reference": str(problem_id),
        "title": _UNRESOLVED_TITLE.format(problem_id),
        "tier": 0,
        "tier_name": "Unrated",
        "tags": [],
    }


def _is_unresolved_problem_information(information: dict, problem_id: int) -> bool:
    """자리표시 메타인지 — 실제 문제 메타와 구분한다.

    티어 0 + 태그 없음만으로는 판정할 수 없다. solved.ac 에 실제로 Unrated 로 등록된
    문제가 그 형태이고, 그것까지 자리표시로 보면 리뷰할 때마다 조회를 다시 하게 된다.
    """
    return (
        information.get("title") == _UNRESOLVED_TITLE.format(problem_id)
        and not information.get("tier")
        and not information.get("tags")
    )


def find_stored_problem(platform: str, problem_reference: str) -> dict | None:
    """문제 목록(DB)에 있는 문제의 메타. 형식이 틀린 입력은 400 이다."""
    reference = problem_reference.strip()
    # LeetCode 번호는 정규 식별자(slug)가 아니라서 형식 검증을 거치지 않고 번호로 찾는다.
    if platform != "leetcode" or not reference.isdigit():
        reference = require_problem_reference(platform, reference)
    problem = db.get_problem(platform, reference)
    if problem is None:
        return None
    return {
        **problem,
        "id": problem["problem_id"],
        "url": api_client.get_problem_url(platform, problem["problem_reference"]),
    }


def fetch_problem_information(platform: str, problem_reference: str | None) -> dict:
    """Codeforces·LeetCode 문제 메타를 원래 사이트에서 읽는다.

    Raises:
        HTTPException: 빈 입력·형식 오류·없는 문제는 400, 원래 사이트 장애는 502.
    """
    fetch_name, empty_message, label = _REMOTE_LOOKUPS[platform]
    if not (problem_reference or "").strip():
        raise HTTPException(status_code=400, detail=empty_message)
    try:
        return getattr(api_client, fetch_name)(problem_reference.strip())
    except api_client.UpstreamUnavailableError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except (ValueError, api_client.ProblemNotFoundError) as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise HTTPException(status_code=502, detail=f"{label} 문제 조회 실패 ({type(e).__name__})") from e


def resolve_problem_information(platform: str, problem_id: int | None, problem_reference: str | None) -> dict:
    """플랫폼별 문제 메타(제목·티어·태그)를 반환한다. LLM 을 쓰지 않는다."""
    if platform == "leetcode":
        # 목록에 있는 문제는 LeetCode 가 응답하지 않아도 리뷰할 수 있어야 한다.
        stored = find_stored_problem(platform, problem_reference or "")
        return stored or fetch_problem_information(platform, problem_reference)
    if platform == "codeforces":
        return fetch_problem_information(platform, problem_reference)

    if platform != "boj":
        raise build_unsupported_platform_response(platform)
    if problem_id is None:
        raise HTTPException(status_code=400, detail="백준 문제 번호를 입력하세요.")

    def _mark_as_boj(information: dict) -> dict:
        information["platform"] = "boj"
        information["problem_reference"] = str(problem_id)
        return information

    cached = db.get_cached_problem_information(problem_id)
    if cached and not _is_unresolved_problem_information(cached, problem_id):
        return _mark_as_boj(cached)

    # 캐시가 없거나 자리표시면 solved.ac 를 다시 시도한다 — 자리표시를 캐시로 인정하면
    # 일시 장애 중 만들어진 메타가 DB 수명 동안 고착된다.
    try:
        information = api_client.get_boj_problem_information(problem_id)
    except (requests.RequestException, api_client.ProblemNotFoundError, ValueError, AttributeError, TypeError) as e:
        logger.warning("solved.ac 문제 조회 실패, 자리표시 메타로 진행한다 (problem_id=%s): %s", problem_id, e)
        return _mark_as_boj(cached or _build_unresolved_problem_information(problem_id))

    if cached:
        # 자리표시로 저장된 과거 행을 실제 메타로 되살린다 — 집계 기준인 '첫 판정 행' 이
        # 자리표시로 남으면 새 리뷰를 아무리 해도 통계가 회복되지 않는다.
        db.refresh_unresolved_problem_metadata(problem_id, information)
    return _mark_as_boj(information)


def _is_scrape_failure(text: str) -> bool:
    """수집 함수가 본문 대신 돌려준 실패 문자열인지 판정한다."""
    stripped = (text or "").strip()
    return not stripped or stripped.startswith(_SCRAPE_FAILURE_PREFIXES)


def resolve_statement(platform: str, information: dict, custom_statement: str | None = None) -> str:
    """LLM 리뷰에 넣을 문제 본문. 사용자가 붙여 넣은(또는 저장된) 본문이 있으면 그것을 쓴다."""
    custom = (custom_statement or "").strip()
    if custom:
        return custom
    if platform == "codeforces":
        scraped = api_client.get_codeforces_problem_statement(information["problem_reference"])
    elif platform == "leetcode":
        scraped = api_client.get_leetcode_problem_statement(information["problem_reference"])
    elif platform == "boj":
        scraped = api_client.get_boj_problem_statement(int(information["problem_reference"]))
    else:
        raise build_unsupported_platform_error(platform)
    return "" if _is_scrape_failure(scraped) else scraped
