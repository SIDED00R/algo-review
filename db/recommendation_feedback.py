"""recommendation_feedback 테이블 CRUD — 추천받은 문제에 남긴 반응. 문제마다 마지막 반응 하나다."""

import logging

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import RecommendationFeedback
from timestamps import get_utc_now_iso

logger = logging.getLogger("uvicorn.error")


def _merge_feedback(feedback: dict) -> None:
    with open_session(commit=True) as session:
        session.merge(RecommendationFeedback(**feedback))


def save_recommendation_feedback(platform: str, problem_reference: str, feedback: str) -> None:
    """추천받은 문제에 남긴 반응을 저장한다. 같은 문제의 앞 반응은 덮어쓴다."""
    values = {
        "platform": platform,
        "problem_reference": problem_reference,
        "feedback": feedback,
        "created_at": get_utc_now_iso(),
    }
    try:
        _merge_feedback(values)
    except IntegrityError as e:
        logger.warning("추천 반응 키 충돌, 다시 저장한다 (시도 1/2): %s", e)
        _merge_feedback(values)


def delete_recommendation_feedback(platform: str, problem_reference: str) -> None:
    """그 문제의 반응을 지운다."""
    with open_session(commit=True) as session:
        session.execute(
            delete(RecommendationFeedback).where(
                RecommendationFeedback.platform == platform,
                RecommendationFeedback.problem_reference == problem_reference,
            )
        )


def clear_recommendation_feedback(platform: str) -> None:
    """그 사이트의 반응을 모두 지운다."""
    with open_session(commit=True) as session:
        session.execute(delete(RecommendationFeedback).where(RecommendationFeedback.platform == platform))


def get_recommendation_feedback(platform: str) -> list[dict]:
    """최근 반응부터 [{problem_reference, feedback, created_at}]."""
    with open_session() as session:
        rows = session.execute(
            select(
                RecommendationFeedback.problem_reference,
                RecommendationFeedback.feedback,
                RecommendationFeedback.created_at,
            )
            .where(RecommendationFeedback.platform == platform)
            .order_by(RecommendationFeedback.created_at.desc())
        ).mappings()
        return [dict(row) for row in rows]
