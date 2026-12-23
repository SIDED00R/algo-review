"""문제 뷰어의 단계별 힌트 — 한 단계를 처음 볼 때만 AI 를 부르고, 받은 힌트는 저장해 다시 쓴다."""

from fastapi import APIRouter, HTTPException

import db
from llm import problem_tutor
from routes.api_schemas import ProblemHintRequest
from routes.request_validation import require_openai_key, require_platform, require_problem_reference
from routes.upstream_failures import run_llm

router = APIRouter()


@router.get("/api/problem/hints/{platform}/{problem_reference}", response_model=None)
def list_problem_hints(platform: str, problem_reference: str) -> dict[str, list[dict]]:
    """지금까지 받은 힌트."""
    platform = require_platform(platform)
    return {"hints": db.get_problem_hints(platform, require_problem_reference(platform, problem_reference))}


@router.post("/api/problem/hints", response_model=None)
def reveal_next_hint(request: ProblemHintRequest) -> dict:
    """step 단계의 힌트. 이미 받은 단계면 저장된 것을 그대로 준다."""
    reference = require_problem_reference(request.platform, request.problem_reference)
    received = db.get_problem_hints(request.platform, reference)
    stored = next((hint for hint in received if hint["step"] == request.step), None)
    if stored is not None:
        return stored
    if request.step != len(received) + 1:
        raise HTTPException(status_code=400, detail="앞 단계의 힌트를 먼저 봐야 합니다.")
    require_openai_key()
    content = run_llm(
        "힌트 생성 실패",
        problem_tutor.write_hint,
        request.platform,
        reference,
        request.title,
        request.statement,
        request.step,
        [hint["content"] for hint in received],
    )
    return {"step": request.step, "content": db.save_problem_hint(request.platform, reference, request.step, content)}
