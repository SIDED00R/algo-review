"""LLM 리뷰 없이 풀이를 GitHub 에 올리고 '리뷰 대기'로 기록한다.

토큰이 없어 /api/review 가 실패할 때 쓰는 경로다. 나중에 /api/rereview 가 이 기록을 채우고
저장소 문서를 갱신한다.
"""

from fastapi import APIRouter, HTTPException

import db
from routes.api_schemas import ReviewRequest
from routes.problem_resolve import resolve_problem_information
from routes.repository_upload import push_review_bundle, require_github_target
from routes.request_validation import require_language

router = APIRouter()

_PENDING_REVIEW = {"efficiency": db.PENDING_EFFICIENCY}


@router.post("/api/review/pending")
def push_without_review(request: ReviewRequest):
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="코드가 비어있습니다.")
    language = require_language(request.language)

    information = resolve_problem_information(request.platform, request.problem_id, request.problem_reference)
    github_repository, github_token = require_github_target()
    # 문제 본문은 넘기지 않고 push_review_bundle 의 스크래핑에 맡긴다 — 재리뷰 push 도
    # 같은 방식이라, 붙여 넣은 본문을 실었다가 나중에 조용히 덮어쓰는 일이 없다.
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
        # 아직 저장소에 문서가 없는 최초 등록 경로 — 스크래핑이 실패해도 본문 없이 등록을 진행한다.
        require_sections=False,
    )

    # push 성공 후에만 기록한다 — 저장소에 없는 유령 기록이 남지 않는다.
    _save_pending_review(information, request.code, language, request.problem_statement or "")
    return {"pushed": True, "repository": github_repository, "path": folder}


def _save_pending_review(information: dict, code: str, language: str, problem_statement: str) -> None:
    db.save_review(
        problem_id=information["id"],
        title=information["title"],
        tier=information["tier"],
        tier_name=information["tier_name"],
        tags=information["tags"],
        code=code,
        feedback="",
        efficiency=db.PENDING_EFFICIENCY,
        strengths=[],
        weaknesses=[],
        platform=information["platform"],
        problem_reference=information["problem_reference"],
        language=language,
        problem_statement=problem_statement,
    )
