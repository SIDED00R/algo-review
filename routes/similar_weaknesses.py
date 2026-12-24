from fastapi import APIRouter

from llm import similar_weaknesses

router = APIRouter()


@router.get("/api/reviews/{review_id}/similar-weaknesses", response_model=None)
def list_similar_weaknesses(review_id: int) -> dict[str, list[dict]]:
    """이 회차의 지적과 비슷한 지난 지적을 돌려준다.

    임베딩이 늦어도 리뷰가 먼저 보이게 따로 부른다.
    """
    return {"weaknesses": similar_weaknesses.find_similar_weaknesses(review_id)}
