"""푼 문제의 집계 — 리뷰와 가져온 기록 두 표를 합쳐 문제 하나를 한 번만 센다."""

from sqlalchemy import func, select

from db.connection import open_session
from db.reviews import parse_codeforces_rating
from db.tables import Review, SolvedHistory


def get_solved_levels(platform: str) -> list[dict]:
    """그 플랫폼에서 푼 문제마다 난이도(level)와 처음 푼 시각(solved_at). 모르면 0 과 빈 문자열이다.

    난이도는 백준 티어, Codeforces 레이팅, LeetCode 난이도다. 가져온 기록은 원래 사이트에서 푼 시각을
    모를 수 있다 — 가져온 시각을 대신 쓰면 가져온 날에 한꺼번에 푼 것으로 보인다.
    """
    review_time = func.coalesce(func.nullif(Review.solved_at, ""), Review.created_at)
    with open_session() as session:
        rows = [
            *session.execute(
                select(Review.problem_reference, Review.tier, Review.tier_name, review_time).where(
                    Review.platform == platform
                )
            ),
            *session.execute(
                select(
                    SolvedHistory.problem_reference,
                    SolvedHistory.tier,
                    SolvedHistory.tier_name,
                    SolvedHistory.solved_at,
                ).where(SolvedHistory.platform == platform)
            ),
        ]

    problems: dict[str, dict] = {}
    for reference, tier, tier_name, solved_at in rows:
        # Codeforces 레이팅은 이름("Codeforces 1400")에만 있고 tier 는 0 이다.
        level = (parse_codeforces_rating(tier_name) or 0) if platform == "codeforces" else tier
        problem = problems.setdefault(reference, {"level": 0, "solved_at": ""})
        problem["level"] = problem["level"] or level
        if solved_at:
            problem["solved_at"] = min(problem["solved_at"] or solved_at, solved_at)
    return list(problems.values())
