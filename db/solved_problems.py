"""푼 문제 — 리뷰와 가져온 기록 두 표를 합쳐 읽는다."""

import json

from sqlalchemy import func, select

from db.connection import open_session
from db.normalize import resolve_tier_name
from db.review_levels import parse_codeforces_rating
from db.tables import Review, SolvedHistory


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

    난이도의 뜻은 `Problem.level` 과 같다. 가져온 기록은 원래 사이트에서 푼 시각을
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
        level = (parse_codeforces_rating(tier_name) or 0) if platform == "codeforces" else tier
        problem = problems.setdefault(reference, {"level": 0, "solved_at": ""})
        problem["level"] = problem["level"] or level
        if solved_at:
            problem["solved_at"] = min(problem["solved_at"] or solved_at, solved_at)
    return list(problems.values())


def get_cached_problem_information(problem_id: int) -> dict | None:
    """저장된 리뷰(최근 것 먼저)나 가져온 기록에서 백준 문제의 제목·티어·태그를 읽는다. 없으면 None."""
    with open_session() as session:
        row = session.execute(
            select(Review.title, Review.tier, Review.tier_name, Review.tags)
            .where(Review.platform == "boj", Review.problem_id == problem_id)
            .order_by(Review.created_at.desc())
            .limit(1)
        ).first()
        if row is None:
            row = session.execute(
                select(SolvedHistory.title, SolvedHistory.tier, SolvedHistory.tier_name, SolvedHistory.tags)
                .where(SolvedHistory.platform == "boj", SolvedHistory.problem_id == problem_id)
                .limit(1)
            ).first()

    if row is None:
        return None

    title, tier, tier_name, tags_json = row
    tags = json.loads(tags_json) if tags_json else []
    return {
        "id": problem_id,
        "title": title,
        "tier": tier,
        "tier_name": resolve_tier_name(tier, tier_name),
        "tags": tags,
    }


def get_solved_references(platform: str) -> set:
    """리뷰·가져온 기록에 있는 그 플랫폼의 problem_reference 집합."""
    with open_session() as session:
        references = set(
            session.scalars(select(Review.problem_reference).where(Review.platform == platform).distinct()).all()
        )
        references |= set(
            session.scalars(select(SolvedHistory.problem_reference).where(SolvedHistory.platform == platform)).all()
        )
    return references


def get_solved_problem_ids() -> set:
    """리뷰하거나 가져온 백준 문제 번호. LeetCode 번호는 백준 번호와 겹쳐 넣지 않는다."""
    with open_session() as session:
        ids = set(session.scalars(select(Review.problem_id).where(Review.platform == "boj").distinct()).all())
        ids |= set(session.scalars(select(SolvedHistory.problem_id).where(SolvedHistory.platform == "boj")).all())
    return ids


def get_solved_problem_keys() -> set[tuple[str, str]]:
    """모든 사이트의 (platform, problem_reference)."""
    with open_session() as session:
        keys = {
            (platform, str(reference))
            for platform, reference in session.execute(
                select(Review.platform, Review.problem_reference).distinct()
            ).all()
        }
        keys |= {
            (platform, str(reference))
            for platform, reference in session.execute(
                select(SolvedHistory.platform, SolvedHistory.problem_reference)
            ).all()
        }
    return keys
