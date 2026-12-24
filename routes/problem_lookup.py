"""문제 번호·slug·URL 을 뷰어가 여는 정규 식별자와 메타로 바꾼다. 찾기 창과 코드 리뷰가 쓴다.

문제 목록(DB)에서 먼저 찾고, 없는 번호만 원래 사이트에 묻는다.
"""

import requests
from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from routes.problem_resolve import resolve_problem_information
from routes.request_validation import require_platform, require_problem_reference
from routes.upstream_failures import build_upstream_failure

router = APIRouter()


def _look_up_stored(platform: str, reference: str) -> dict | None:
    """문제 목록에 있는 문제. 형식이 틀린 입력은 400 이다."""
    reference = reference.strip()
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


def _look_up_boj(reference: str) -> dict:
    """백준 번호 → solved.ac 메타. 없는 문제는 400, solved.ac 장애는 502."""
    reference = require_problem_reference("boj", reference)
    try:
        information = api_client.get_boj_problem_information(int(reference))
    except api_client.ProblemNotFoundError as e:
        # solved.ac 에는 있지만 다른 OJ(정올 등)에만 있는 번호다.
        raise HTTPException(status_code=400, detail=f"백준에 없는 문제입니다: {reference}") from e
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            raise HTTPException(status_code=400, detail=f"백준에 없는 문제입니다: {reference}") from e
        raise build_upstream_failure("solved.ac 문제 조회 실패", e) from e
    except Exception as e:
        raise build_upstream_failure("solved.ac 문제 조회 실패", e) from e
    return {
        **information,
        "problem_reference": str(information["id"]),
        "url": api_client.get_problem_url("boj", information["id"]),
    }


@router.get("/api/problem/lookup", response_model=None)
def look_up_problem(platform: str, reference: str = "") -> dict:
    """문제 번호·slug·URL 을 정규 식별자와 메타로 바꾼다.

    Raises:
        HTTPException: 빈 입력·형식 오류·없는 문제는 400, 원래 사이트 장애는 502.
    """
    platform = require_platform(platform)
    information = _look_up_stored(platform, reference)
    if information is None and platform == "boj":
        information = _look_up_boj(reference)
    elif information is None:
        information = resolve_problem_information(platform, None, reference)
    return {
        "platform": platform,
        "problem_reference": information["problem_reference"],
        "problem_id": information.get("id") or None,
        "title": information["title"],
        "tier_name": information["tier_name"],
        "url": information.get("url"),
    }
