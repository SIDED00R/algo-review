"""문제 번호 → 뷰어가 열 수 있는 정규 식별자 + 메타. 홈의 '문제 바로 열기' 카드와 ⌘K 팔레트가 쓴다.

뷰어(`openProblemModal`)는 정규 ref(`1000`·`1530D`·`two-sum`)를 전제한다 — 임시 저장 키·LeetCode 채점기·
push 본문 매칭이 그 값으로 맞춰진다. CF·LeetCode 입력(번호·slug·URL)을 정규 ref 로 푸는 일은 리뷰 라우터들이
쓰는 `resolve_problem_information` 를 재사용하고, 백준은 solved.ac 를 직접 조회한다(LLM 호출 없음).
"""

import asyncio

import requests
from fastapi import APIRouter, HTTPException

import clients as api_client
from routes.problem_resolve import resolve_problem_information
from routes.request_validation import require_platform, require_problem_reference
from routes.upstream_failures import build_upstream_failure

router = APIRouter()


def _look_up_boj(reference: str) -> dict:
    """백준 번호 → solved.ac 메타. DB 를 읽지 않는다. 없는 문제는 400, solved.ac 장애는 502."""
    reference = require_problem_reference("boj", reference)
    try:
        information = api_client.get_problem_information(int(reference))
    except api_client.ProblemNotFoundError:
        # solved.ac 에는 있지만 다른 OJ(정올 등)에만 있는 번호다.
        raise HTTPException(status_code=400, detail=f"백준에 없는 문제입니다: {reference}") from None
    except requests.HTTPError as e:
        if e.response is not None and e.response.status_code == 404:
            raise HTTPException(status_code=400, detail=f"백준에 없는 문제입니다: {reference}") from None
        raise build_upstream_failure("solved.ac 문제 조회 실패", e) from e
    except Exception as e:
        raise build_upstream_failure("solved.ac 문제 조회 실패", e) from e
    return {
        **information,
        "problem_reference": str(information["id"]),
        "url": api_client.get_problem_url("boj", information["id"]),
    }


@router.get("/api/problem/lookup", response_model=None)
async def look_up_problem(platform: str, reference: str = "") -> dict:
    platform = require_platform(platform)
    # 동기 requests(스냅샷 수 MB·30초) — 이벤트 루프를 막지 않게 스레드로 뺀다.
    # 빈 입력·형식 오류·없는 문제는 400, 상류 장애는 502 다.
    if platform == "boj":
        information = await asyncio.to_thread(_look_up_boj, reference)
    else:
        information = await asyncio.to_thread(resolve_problem_information, platform, None, reference)
    return {
        "platform": platform,
        "problem_reference": information["problem_reference"],
        "problem_id": information.get("id") or None,
        "title": information["title"],
        "tier_name": information["tier_name"],
        "url": information.get("url"),
    }
