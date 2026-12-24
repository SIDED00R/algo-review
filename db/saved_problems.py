"""saved_problems 테이블 CRUD — '나중에 풀기'로 담은 문제. 리뷰를 저장하면 db.save_review 가 뺀다."""

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import SavedProblem
from timestamps import get_utc_now_iso


def save_problem_for_later(platform: str, problem_reference: str, problem_id: int, title: str, tier_name: str) -> None:
    """문제를 '나중에 풀기'에 담는다. 이미 담은 문제면 처음 담은 시각을 그대로 둔다."""
    with open_session() as session:
        if session.get(SavedProblem, (platform, problem_reference)) is not None:
            return
        session.add(
            SavedProblem(
                platform=platform,
                problem_reference=problem_reference,
                problem_id=problem_id,
                title=title,
                tier_name=tier_name,
                created_at=get_utc_now_iso(),
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # 두 탭이 동시에 담았다 — 이미 담긴 상태라 할 일이 없다


def get_saved_problems() -> list[dict]:
    """최근에 담은 것부터."""
    with open_session() as session:
        problems = session.scalars(select(SavedProblem).order_by(SavedProblem.created_at.desc())).all()
        return [
            {
                "platform": problem.platform,
                "problem_reference": problem.problem_reference,
                "problem_id": problem.problem_id,
                "title": problem.title,
                "tier_name": problem.tier_name,
                "created_at": problem.created_at,
            }
            for problem in problems
        ]


def delete_saved_problem(platform: str, problem_reference: str) -> None:
    """문제를 '나중에 풀기'에서 뺀다. 담지 않은 문제면 아무것도 하지 않는다."""
    with open_session(commit=True) as session:
        session.execute(
            delete(SavedProblem).where(
                SavedProblem.platform == platform, SavedProblem.problem_reference == problem_reference
            )
        )
