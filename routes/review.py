from fastapi import APIRouter, HTTPException

from llm import code_review
from routes.api_schemas import ReviewRequest, ReviewResponse
from routes.problem_resolve import resolve_problem_information, resolve_statement
from routes.request_validation import require_language, require_openai_key
from routes.review_response import save_and_build_response
from routes.upstream_failures import run_llm

router = APIRouter()


@router.post("/api/review", response_model=ReviewResponse)
def review_code(request: ReviewRequest) -> ReviewResponse:
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="코드가 비어있습니다.")
    language = require_language(request.language)
    require_openai_key()

    problem_information = resolve_problem_information(request.platform, request.problem_id, request.problem_reference)
    statement = resolve_statement(request.platform, problem_information, request.problem_statement)

    result = run_llm(
        "코드 분석 실패", code_review.analyze_code, problem_information, statement, request.code, language=language
    )

    # 위 statement 가 아니라 붙여 넣은 원문을 저장한다(db/tables.py 의 Review.problem_statement).
    return save_and_build_response(
        problem_information,
        request.code,
        result,
        language,
        request.problem_statement or "",
        solve_seconds=request.solve_seconds,
    )
