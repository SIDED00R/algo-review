"""푼 문제와 푼 시각 — 리뷰와 가져온 기록 두 표를 합쳐 읽는다."""

from sqlalchemy import func, select

from db.connection import open_session
from db.tables import Review, SolvedHistory
from db.tier_history import parse_codeforces_rating


def get_submission_times(since: str) -> list[str]:
    """since(UTC ISO 문자열) 이후 문제를 푼 시각을 오래된 순으로 돌려준다.

    모든 회차의 제출과, 원래 사이트에서 푼 시각을 아는 가져온 기록이다. 가져온 기록을 리뷰한 회차는 리뷰한
    시각이 아니라 푼 시각으로 센다.
    """
    review_time = func.coalesce(func.nullif(Review.solved_at, ""), Review.created_at)
    with open_session() as session:
        times = list(session.scalars(select(review_time).where(review_time >= since)).all())
        times += session.scalars(select(SolvedHistory.solved_at).where(SolvedHistory.solved_at >= since)).all()
    return sorted(times)


def get_solved_levels(platform: str) -> list[dict]:
    """그 플랫폼에서 푼 문제마다 하나씩, 난이도(level)와 처음 푼 시각(solved_at). 모르면 0 과 빈 문자열이다.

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
