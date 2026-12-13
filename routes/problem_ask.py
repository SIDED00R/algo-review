"""문제 뷰어 질문 — 열린 문제에 대한 질문에 LLM 답을 돌려준다(대화는 저장하지 않는다)."""

from fastapi import APIRouter

import problem_tutor
from routes.api_schemas import ProblemAskRequest
from routes.request_validation import require_openai_key
from routes.upstream_failures import run_llm

router = APIRouter()


@router.post("/api/problem/ask")
def ask_about_problem(req: ProblemAskRequest):
    require_openai_key()
    answer, model = run_llm(
        "질문 답변 실패",
        problem_tutor.answer_question,
        req.platform,
        req.problem_reference,
        req.title,
        req.statement,
        req.question,
        req.code,
        [turn.model_dump() for turn in req.history],
    )
    return {"answer": answer, "model": model}
