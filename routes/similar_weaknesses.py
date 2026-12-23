from fastapi import APIRouter

from llm import similar_weaknesses

router = APIRouter()


@router.get("/api/reviews/{review_id}/similar-weaknesses", response_model=None)
def list_similar_weaknesses(review_id: int) -> dict[str, list[dict]]:
    """리뷰와 따로 부른다 — 임베딩이 늦거나 실패해도 리뷰는 먼저 보인다."""
    return {"weaknesses": similar_weaknesses.find_similar_weaknesses(review_id)}
