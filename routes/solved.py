from fastapi import APIRouter, HTTPException, Query

import db
from llm import code_review
from routes.api_schemas import ReviewResponse
from routes.problem_resolve import resolve_problem_information, resolve_statement
from routes.request_validation import (
    build_unsupported_platform_response,
    require_openai_key,
    require_platform,
    require_reviewable_code,
)
from routes.review_response import save_and_build_response
from routes.upstream_failures import run_llm

router = APIRouter()


@router.post("/api/review-imported/{platform}/{problem_reference}", response_model=None)
def review_imported(platform: str, problem_reference: str) -> ReviewResponse:
    platform = require_platform(platform)
    require_openai_key()

    # 조회-리뷰-삭제를 나누면 여러 요청이 전부 조회를 통과해 각자 유료 LLM 호출을 한다.
    # 삭제를 선점으로 써서 한 요청만 진행시킨다. 실패하면 아래에서 되돌린다.
    problem = db.claim_solved_problem(platform, problem_reference)
    if not problem:
        raise HTTPException(status_code=404, detail="가져온 기록에서 해당 문제를 찾을 수 없습니다.")

    try:
        response = _review_claimed_problem(platform, problem_reference, problem)
    except Exception:
        _restore_claimed_problem(platform, problem_reference, problem)
        raise
    # 리뷰가 저장되기 전에 돈 가져오기는 이 문제를 새 문제로 보고 다시 넣는다. 리뷰한 문제는 원래 가져오지 않는다.
    db.claim_solved_problem(platform, problem_reference)
    return response


def _restore_claimed_problem(platform: str, problem_reference: str, problem: dict) -> None:
    """선점한 행을 되돌린다 — 리뷰가 실패하면 목록에서 사라지면 안 된다."""
    db.save_solved_problem(
        problem["problem_id"],
        problem.get("title", ""),
        problem.get("tier", 0),
        problem.get("tags", []),
        code=problem.get("code", ""),
        language=problem.get("language", ""),
        platform=platform,
        problem_reference=problem_reference,
        tier_name=problem.get("tier_name", ""),
        imported_at=problem.get("imported_at", ""),
        solved_at=problem.get("solved_at", ""),
    )


def _review_claimed_problem(platform: str, problem_reference: str, problem: dict):
    if not problem.get("code"):
        raise HTTPException(status_code=400, detail="저장된 코드가 없습니다. 코드를 포함해 다시 가져와 주세요.")
    require_reviewable_code(problem["code"])

    problem_information = _build_imported_problem_information(platform, problem_reference, problem)

    # 수집 함수는 예외 대신 실패 문자열을 반환한다 — 리뷰·재리뷰와 같은 해석기를 써서
    # 실패를 빈 본문으로 바꾼다.
    statement = resolve_statement(platform, problem_information)

    result = run_llm(
        "코드 분석 실패",
        code_review.analyze_code,
        problem_information,
        statement,
        problem["code"],
        language=problem.get("language", ""),
    )

    # solved 기록의 제목·태그·식별자를 쓰되 빈 값으로 덮지 않는다 — CF 는 문제 조회에서
    # 받아오므로 solved 행이 비어 있으면 그걸 살려야 한다.
    problem_information["platform"] = platform
    problem_information["problem_reference"] = problem_reference
    if problem.get("title"):
        problem_information["title"] = problem["title"]
    if problem.get("tags"):
        problem_information["tags"] = problem["tags"]

    return save_and_build_response(
        problem_information,
        problem["code"],
        result,
        problem.get("language", ""),
        solved_at=problem.get("solved_at", ""),
    )


def _build_imported_problem_information(platform: str, problem_reference: str, problem: dict) -> dict:
    if platform in ("codeforces", "leetcode"):
        # 조회 실패를 400·502 로 바꾸는 공용 해석기를 쓴다. 직접 호출하면 ValueError 가 500 으로 샌다.
        return resolve_problem_information(platform, None, problem_reference)
    if platform == "boj":
        problem_id = problem["problem_id"]
        return {
            "id": problem_id,
            "platform": "boj",
            "problem_reference": str(problem_id),
            "title": problem["title"],
            "tier": problem["tier"],
            "tier_name": problem["tier_name"],  # normalize_common_row 가 항상 채운다
            "tags": problem["tags"],
        }
    raise build_unsupported_platform_response(platform)


@router.delete("/api/solved-history", response_model=None)
def clear_solved_history() -> dict[str, bool]:
    db.clear_solved_history()
    return {"ok": True}


@router.get("/api/solved-history/{platform}/{problem_reference}", response_model=None)
def get_solved_history_detail(platform: str, problem_reference: str) -> dict[str, str]:
    platform = require_platform(platform)
    problem = db.get_solved_problem(platform, problem_reference)
    if not problem:
        raise HTTPException(status_code=404, detail="가져온 기록에서 해당 문제를 찾을 수 없습니다.")
    return {"code": problem.get("code", "")}


@router.get("/api/solved-history", response_model=None)
def get_solved_history(
    query: str = Query(""),
    platform: str = Query(""),
    tier_min: int | None = Query(None),
    tier_max: int | None = Query(None),
    sort: str = Query("date-desc"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1),
) -> dict:
    return db.get_solved_history(
        query=query, platform=platform, tier_min=tier_min, tier_max=tier_max, sort=sort, page=page, per_page=per_page
    )
