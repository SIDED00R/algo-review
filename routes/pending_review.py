"""LLM 리뷰 없이 풀이를 GitHub 에 올리고 '리뷰 대기'로 기록한다.

토큰이 없어 /api/review 가 실패할 때 쓰는 경로다. 나중에 /api/rereview 가 이 기록을 채우고
저장소 문서를 갱신한다.
"""

from fastapi import APIRouter, HTTPException

import db
from routes.api_schemas import ReviewRequest
from routes.problem_resolve import resolve_problem_info
from routes.repository_upload import push_review_bundle, require_github_target
from routes.request_validation import require_language

router = APIRouter()

_PENDING_REVIEW = {"efficiency": db.PENDING_EFFICIENCY}


@router.post("/api/review/pending")
def push_without_review(req: ReviewRequest):
    if not req.code.strip():
        raise HTTPException(status_code=400, detail="코드가 비어있습니다.")
    language = require_language(req.language)

    info = resolve_problem_info(req.platform, req.problem_id, req.problem_ref)
    github_repo, github_token = require_github_target()
    # 문제 본문은 넘기지 않고 push_review_bundle 의 스크래핑에 맡긴다 — 재리뷰 push 도
    # 같은 방식이라, 붙여 넣은 본문을 실었다가 나중에 조용히 덮어쓰는 일이 없다.
    folder = push_review_bundle(
        github_repo,
        github_token,
        platform=info["platform"],
        problem_ref=info["problem_ref"],
        title=info["title"],
        tier_name=info["tier_name"],
        tags=info["tags"],
        language=language,
        code=req.code,
        url=info.get("url", ""),
        review=_PENDING_REVIEW,
        # 아직 저장소에 문서가 없는 최초 등록 경로 — 스크래핑이 실패해도 본문 없이 등록을 진행한다.
        require_sections=False,
    )

    # push 성공 후에만 기록한다 — 저장소에 없는 유령 기록이 남지 않는다.
    _save_pending_review(info, req.code, language, req.problem_statement or "")
    return {"pushed": True, "repo": github_repo, "path": folder}


def _save_pending_review(info: dict, code: str, language: str, problem_statement: str) -> None:
    db.save_review(
        problem_id=info["id"],
        title=info["title"],
        tier=info["tier"],
        tier_name=info["tier_name"],
        tags=info["tags"],
        code=code,
        feedback="",
        efficiency=db.PENDING_EFFICIENCY,
        strengths=[],
        weaknesses=[],
        platform=info["platform"],
        problem_ref=info["problem_ref"],
        language=language,
        problem_statement=problem_statement,
    )
