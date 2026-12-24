"""problem_hints 테이블 CRUD — 받은 단계별 힌트. 저장해 두고 같은 단계는 AI 에 다시 묻지 않는다."""

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import ProblemHint
from timestamps import get_utc_now_iso


def get_problem_hints(platform: str, problem_reference: str) -> list[dict]:
    """받은 힌트를 단계 순으로 [{step, content}]."""
    with open_session() as session:
        rows = session.execute(
            select(ProblemHint.step, ProblemHint.content)
            .where(ProblemHint.platform == platform, ProblemHint.problem_reference == problem_reference)
            .order_by(ProblemHint.step)
        ).mappings()
        return [dict(row) for row in rows]


def save_problem_hint(platform: str, problem_reference: str, step: int, content: str) -> str:
    """힌트를 저장하고 저장된 내용을 돌려준다. 다른 요청이 같은 단계를 먼저 저장했으면 그 내용이다."""
    key = (platform, problem_reference, step)
    with open_session() as session:
        session.add(
            ProblemHint(
                platform=platform,
                problem_reference=problem_reference,
                step=step,
                content=content,
                created_at=get_utc_now_iso(),
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # 다른 요청이 같은 단계를 먼저 저장했다. 아래에서 그 내용을 읽는다
        return session.get(ProblemHint, key).content
