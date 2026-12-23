"""문제 뷰어 질문 — 열린 문제에 대한 질문에 LLM 답을 돌려준다(대화는 저장하지 않는다)."""

from fastapi import APIRouter

from llm import problem_tutor
from routes.api_schemas import ProblemAskRequest
from routes.request_validation import require_openai_key
from routes.upstream_failures import run_llm

router = APIRouter()


@router.post("/api/problem/ask", response_model=None)
def ask_about_problem(request: ProblemAskRequest) -> dict[str, str]:
    require_openai_key()
    answer, model = run_llm(
        "질문 답변 실패",
        problem_tutor.answer_question,
        request.platform,
        request.problem_reference,
        request.title,
        request.statement,
        request.question,
        request.code,
        [turn.model_dump() for turn in request.history],
    )
    return {"answer": answer, "model": model}
