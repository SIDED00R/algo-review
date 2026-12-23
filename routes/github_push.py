from fastapi import APIRouter

import db
from routes.api_schemas import PushReviewRequest
from routes.repository_upload import push_review_bundle, require_github_target
from routes.request_validation import require_language, require_problem_reference

router = APIRouter()


@router.post("/api/push-review", response_model=None)
def push_review_to_github(request: PushReviewRequest) -> dict:
    language = require_language(request.language)
    # 조회와 push 가 **같은 식별자** 를 써야 한다. 정규화 전 값으로 조회하면 `4/A` 가 0건을
    # 받고, push 는 정규화된 `4A` 경로로 나가 그 문제의 README 를 리뷰 섹션 없이 덮어쓴다.
    problem_reference = require_problem_reference(request.platform, request.problem_reference)
    github_repository, github_token = require_github_target()

    # 저장된 최신 리뷰를 README 에 함께 싣는다 — 리뷰 직후 push 이므로 방금 결과가 최신 행이다.
    reviews = db.get_reviews_by_problem(request.platform, problem_reference)
    latest = reviews[0] if reviews else None
    # 요청에 본문이 없으면 저장된 본문으로 대신한다 — 빈 섹션으로 README 를 재생성해
    # 기존 문제 설명을 지우지 않도록. 회차 중 본문이 있는 가장 최근 것을 쓴다.
    description = request.description or db.get_stored_problem_statement(request.platform, problem_reference)
    folder = push_review_bundle(
        github_repository,
        github_token,
        platform=request.platform,
        problem_reference=problem_reference,
        title=request.title,
        tier_name=request.tier_name,
        tags=request.tags,
        language=language,
        code=request.code,
        url=request.url,
        review=latest,
        description=description,
        input_description=request.input_description,
        output_description=request.output_description,
    )
    return {"pushed": True, "repository": github_repository, "path": folder}
