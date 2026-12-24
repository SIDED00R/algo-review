"""리뷰의 '개선할 점' 읽기."""

import json

from sqlalchemy import select

from db.connection import open_session
from db.tables import Review


def get_weaknesses(platform: str) -> list[dict]:
    """판정이 있는 회차의 '개선할 점'을 최근 것부터 돌려준다. 없는 회차는 뺀다."""
    with open_session() as session:
        rows = session.execute(
            select(
                Review.platform,
                Review.problem_reference,
                Review.problem_id,
                Review.title,
                Review.tier_name,
                Review.weaknesses,
                Review.created_at,
            )
            .where(Review.platform == platform, Review.weaknesses.not_in(("[]", "null", "")))
            .order_by(Review.created_at.desc())
        ).mappings()
        return [{**row, "weaknesses": json.loads(row["weaknesses"])} for row in rows]
