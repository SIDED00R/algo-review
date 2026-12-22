"""LeetCode 채점기 라우트 — 뷰어의 '예제 실행'(interpret_solution)과 'LeetCode 에 제출'(submit).

둘 다 서버에 저장된 계정 하나(LEETCODE_SESSION)로 호출한다 — 개인용 앱이다. 요청자를 구분하지 않고
프로세스 전역 분당 상한을 둔다(몰린 호출로 계정이 제한되는 것을 막는 몫). 요청자는 운영의 로그인 게이트가 한정한다.
"""

import logging
import threading
import time

from fastapi import APIRouter, HTTPException

import clients as api_client
from clients import ProblemNotFoundError, UpstreamUnavailableError
from clients.leetcode import normalize_leetcode_problem_reference
from clients.leetcode_judge import (
    JUDGE_LANGUAGES,
    LeetCodeRateLimitedError,
    LeetCodeSessionError,
    run_examples,
    submit_solution,
)
from routes.api_schemas import LeetcodeRunRequest, LeetcodeSubmitRequest

router = APIRouter()
logger = logging.getLogger("uvicorn.error")

_GLOBAL_LIMIT_PER_MINUTE = 20
_rate_lock = threading.Lock()
_recent_calls: list[float] = []


def _enforce_rate_limit() -> None:
    now = time.time()
    with _rate_lock:
        _recent_calls[:] = [called_at for called_at in _recent_calls if called_at > now - 60]
        if len(_recent_calls) >= _GLOBAL_LIMIT_PER_MINUTE:
            raise HTTPException(status_code=429, detail="LeetCode 호출이 너무 잦습니다. 잠시 후 다시 시도해주세요.")
        _recent_calls.append(now)


def reset_rate_limit() -> None:
    """프로세스 로컬 호출 기록을 비운다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
    with _rate_lock:
        _recent_calls.clear()


def _resolve(problem_reference: str, language: str) -> tuple[str, str]:
    """(slug, question_id). 형식 오류 400, 없는 문제 404, 채점기가 모르는 언어 400."""
    if language not in JUDGE_LANGUAGES:
        raise HTTPException(status_code=400, detail=f"LeetCode 채점기가 지원하지 않는 언어: {language}")
    try:
        slug = normalize_leetcode_problem_reference(problem_reference)
        raw = api_client.scrape_leetcode_problem(slug)
    except ProblemNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except UpstreamUnavailableError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from None
    if not raw.get("question_id"):
        raise HTTPException(status_code=502, detail="LeetCode 문제의 내부 번호를 받지 못했습니다.")
    return slug, raw["question_id"]


def _call_judge(action: str, call, *args) -> dict:
    try:
        return call(*args)
    except LeetCodeSessionError as e:
        raise HTTPException(status_code=401, detail=str(e)) from None
    except LeetCodeRateLimitedError as e:
        raise HTTPException(status_code=429, detail=str(e)) from None
    except UpstreamUnavailableError as e:
        raise HTTPException(status_code=502, detail=str(e)) from None
    except Exception as e:
        # 쿠키를 실은 호출 경로다 — 예외 원문을 노출하지 않고 타입명만 노출한다.
        logger.warning("LeetCode %s 실패: %s", action, type(e).__name__)
        raise HTTPException(status_code=502, detail=f"LeetCode {action} 실패 ({type(e).__name__})") from e


@router.post("/api/leetcode/run", response_model=None)
def run_leetcode_examples(request: LeetcodeRunRequest) -> dict:
    if not request.cases:
        raise HTTPException(status_code=400, detail="실행할 예제가 없습니다.")
    _enforce_rate_limit()
    slug, question_id = _resolve(request.problem_reference, request.language)
    return _call_judge("예제 실행", run_examples, slug, question_id, request.language, request.code, request.cases)


@router.post("/api/leetcode/submit", response_model=None)
def submit_to_leetcode(request: LeetcodeSubmitRequest) -> dict:
    _enforce_rate_limit()
    slug, question_id = _resolve(request.problem_reference, request.language)
    return _call_judge("제출", submit_solution, slug, question_id, request.language, request.code)
