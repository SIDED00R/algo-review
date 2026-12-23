"""LLM 리뷰 없이 풀이를 GitHub 에 올리고 '리뷰 대기'로 기록한다.

토큰이 없어 /api/review 가 실패할 때 쓰는 경로다. 나중에 /api/rereview 가 이 기록을 채우고
저장소 문서를 갱신한다.
"""

from fastapi import APIRouter, HTTPException

import db
from definitions.review_efficiency import PENDING_EFFICIENCY
from routes.api_schemas import ReviewRequest
from routes.problem_resolve import resolve_problem_information
from routes.repository_upload import push_review_bundle, require_github_target
from routes.request_validation import require_language

router = APIRouter()

_PENDING_REVIEW = {"efficiency": PENDING_EFFICIENCY}


@router.post("/api/review/pending", response_model=None)
def push_without_review(request: ReviewRequest) -> dict:
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="코드가 비어있습니다.")
    language = require_language(request.language)

    information = resolve_problem_information(request.platform, request.problem_id, request.problem_reference)
    github_repository, github_token = require_github_target()
    # 이미 올린 문제도 이 경로로 다시 올라온다. 붙여 넣은 본문 → 저장된 본문 순으로 넘기고
    # 둘 다 없을 때만 스크래핑한다 — 재리뷰 push 가 같은 순서로 이 회차 본문을 싣는다.
    folder = push_review_bundle(
        github_repository,
        github_token,
        platform=information["platform"],
        problem_reference=information["problem_reference"],
        title=information["title"],
        tier_name=information["tier_name"],
        tags=information["tags"],
        language=language,
        code=request.code,
        url=information.get("url", ""),
        review=_PENDING_REVIEW,
        description=request.problem_statement
        or db.get_stored_problem_statement(information["platform"], information["problem_reference"]),
    )

    # push 성공 후에만 기록한다 — 저장소에 없는 유령 기록이 남지 않는다.
    _save_pending_review(information, request, language)
    return {"pushed": True, "repository": github_repository, "path": folder}


def _save_pending_review(information: dict, request: ReviewRequest, language: str) -> None:
    db.save_review(
        problem_id=information["id"],
        title=information["title"],
        tier=information["tier"],
        tier_name=information["tier_name"],
        tags=information["tags"],
        code=request.code,
        feedback="",
        efficiency=PENDING_EFFICIENCY,
        strengths=[],
        weaknesses=[],
        platform=information["platform"],
        problem_reference=information["problem_reference"],
        language=language,
        problem_statement=request.problem_statement or "",
        solve_seconds=request.solve_seconds,
    )
