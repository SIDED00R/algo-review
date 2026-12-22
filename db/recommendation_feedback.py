"""recommendation_feedback 테이블 CRUD — 추천받은 문제에 남긴 반응. 문제마다 마지막 반응 하나다."""

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import RecommendationFeedback
from timestamps import get_utc_now_iso


def _merge_feedback(feedback: dict) -> None:
    with open_session(commit=True) as session:
        session.merge(RecommendationFeedback(**feedback))


def save_recommendation_feedback(platform: str, problem_reference: str, feedback: str) -> None:
    values = {
        "platform": platform,
        "problem_reference": problem_reference,
        "feedback": feedback,
        "created_at": get_utc_now_iso(),
    }
    try:
        _merge_feedback(values)
    except IntegrityError:
        # merge 는 SELECT 후 없으면 INSERT 다. 재시도 시점에는 행이 있어 UPDATE 가 된다.
        _merge_feedback(values)


def delete_recommendation_feedback(platform: str, problem_reference: str) -> None:
    with open_session(commit=True) as session:
        session.execute(
            delete(RecommendationFeedback).where(
                RecommendationFeedback.platform == platform,
                RecommendationFeedback.problem_reference == problem_reference,
            )
        )


def clear_recommendation_feedback(platform: str) -> None:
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
