"""weakness_embeddings 테이블 — '개선할 점' 문장의 벡터를 저장하고, 가까운 지난 문장을 찾는다."""

import json
import logging
from itertools import groupby

from sqlalchemy import Float, Row, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased

from db.connection import open_session
from db.tables import Review, WeaknessEmbedding

logger = logging.getLogger("uvicorn.error")


def get_reviews_without_embeddings(model: str) -> list[dict]:
    """'개선할 점'이 있는데 그 모델의 벡터가 없는 회차 [{id, weaknesses}] 를 최근 것부터 돌려준다."""
    embedded_ids = select(WeaknessEmbedding.review_id).where(WeaknessEmbedding.model == model)
    with open_session() as session:
        rows = session.execute(
            select(Review.id, Review.weaknesses)
            .where(Review.weaknesses.not_in(("[]", "null", "")), Review.id.not_in(embedded_ids))
            .order_by(Review.created_at.desc())
        ).all()
    return [{"id": review_id, "weaknesses": json.loads(weaknesses)} for review_id, weaknesses in rows]


def save_weakness_embeddings(model: str, embeddings: list[tuple[int, int, list[float]]]) -> None:
    """(회차 id, 문장 순번, 벡터) 들을 회차마다 따로 저장한다. 다른 모델의 벡터가 있던 문장은 덮어쓴다."""
    # 한 트랜잭션에 묶으면 같은 회차들을 다른 순서로 채우는 두 요청이 서로를 기다려 교착에 빠진다.
    for review_id, rows in groupby(embeddings, key=lambda row: row[0]):
        try:
            with open_session(commit=True) as session:
                for _, position, embedding in rows:
                    session.merge(
                        WeaknessEmbedding(review_id=review_id, position=position, model=model, embedding=embedding)
                    )
        except IntegrityError:
            # merge 는 SELECT 뒤 INSERT 라 같은 회차를 동시에 채우면 늦은 쪽이 키에 걸린다. 같은 벡터라 버려도 된다.
            logger.info("약점 임베딩 동시 쓰기 충돌 — 다른 요청이 먼저 채웠다: 회차 %d", review_id)


def find_similar_weaknesses(review_id: int, model: str, max_distance: float) -> list[dict]:
    """그 회차의 문장마다 코사인 거리가 max_distance 아래인 지난 문장을 가까운 것부터 돌려준다.

    같은 문제의 다른 회차는 뺀다 — 고쳐 다시 내면 같은 지적이 되풀이된다.
    """
    current, past = aliased(WeaknessEmbedding), aliased(WeaknessEmbedding)
    current_review, past_review = aliased(Review), aliased(Review)
    distance = func.cosine_distance(current.embedding, past.embedding, type_=Float)
    with open_session() as session:
        rows = session.execute(
            select(
                current.position,
                current_review.weaknesses.label("current_weaknesses"),
                past.position.label("past_position"),
                past_review.weaknesses.label("past_weaknesses"),
                past_review.id.label("past_review_id"),
                past_review.platform,
                past_review.problem_reference,
                past_review.title,
                past_review.created_at,
            )
            .join(current_review, current_review.id == current.review_id)
            .join(past, past.model == current.model)
            .join(past_review, past_review.id == past.review_id)
            .where(
                current.review_id == review_id,
                current.model == model,
                past_review.created_at < current_review.created_at,
                or_(
                    past_review.platform != current_review.platform,
                    past_review.problem_reference != current_review.problem_reference,
                ),
                distance < max_distance,
            )
            .order_by(distance)
        ).all()
    return [_build_match(row) for row in rows]


def _build_match(row: Row) -> dict:
    return {
        "weakness": json.loads(row.current_weaknesses)[row.position],
        "text": json.loads(row.past_weaknesses)[row.past_position],
        "review_id": row.past_review_id,
        "platform": row.platform,
        "problem_reference": row.problem_reference,
        "title": row.title,
        "created_at": row.created_at,
    }
