"""문제의 공개 예제만 — 코드 리뷰 탭의 '예제 실행'이 쓴다.

문제 뷰어 응답(`/api/problem/...`)은 본문 번역(AI 호출)을 함께 해 예제만 필요한 화면이 쓰기에 무겁다.
뷰어가 이미 받아 둔 문제면 그 응답의 예제를 그대로 쓴다.
"""

import requests
from fastapi import APIRouter, HTTPException

import clients as api_client
from clients.leetcode_judge import split_example_cases
from routes.problem_cache import viewer_cache
from routes.request_validation import (
    build_unsupported_platform_response,
    require_platform,
    require_problem_reference,
)
from routes.upstream_failures import build_upstream_failure

router = APIRouter()

# 뷰어 라우터들이 쓰는 캐시 키의 접두사.
_VIEWER_CACHE_PREFIX = {"boj": "boj", "codeforces": "cf", "leetcode": "lc"}


@router.get("/api/problem/samples", response_model=None)
def list_problem_samples(platform: str, reference: str) -> dict[str, list[dict]]:
    """`{"samples": [{input, output}]}`. LeetCode 예제는 입력만 있고 기대 출력은 채점기가 계산한다."""
    platform = require_platform(platform)
    reference = require_problem_reference(platform, reference)
    cached = viewer_cache.get_cached(f"{_VIEWER_CACHE_PREFIX[platform]}:{reference}")
    return {"samples": cached["samples"] if cached else _fetch_samples(platform, reference)}


def _fetch_samples(platform: str, reference: str) -> list[dict]:
    try:
        return _scrape_samples(platform, reference)
    except HTTPException:
        raise
    except api_client.ProblemNotFoundError as e:
        raise HTTPException(status_code=404, detail=str(e)) from None
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            raise HTTPException(status_code=404, detail=f"없는 문제입니다: {reference}") from None
        raise build_upstream_failure("예제 조회 실패", e) from e
    except Exception as e:
        raise build_upstream_failure("예제 조회 실패", e) from e


def _scrape_samples(platform: str, reference: str) -> list[dict]:
    if platform == "boj":
        return api_client.scrape_boj_problem(int(reference))["samples"]
    if platform == "codeforces":
        return api_client.scrape_codeforces_problem(reference)["samples"]
    if platform == "leetcode":
        raw = api_client.scrape_leetcode_problem(reference)
        cases = split_example_cases(raw.get("example_testcases", ""), raw.get("metadata", ""))
        return [{"input": case} for case in cases]
    raise build_unsupported_platform_response(platform)
