"""리뷰한 문제의 난이도 — 최근 평균과 성장 곡선."""

from sqlalchemy import func, select

from db.connection import open_session
from db.tables import Review

_AVERAGE_TIER_WINDOW = 30  # UI 표시("최근 30개")와 일치

# 'Codeforces N' 라벨이 붙은 CF 리뷰 행의 술어.
_CODEFORCES_RATED = (
    Review.platform == "codeforces",
    Review.tier_name.like("Codeforces %"),
    Review.tier_name != "Codeforces Unrated",
)


def get_average_tier(platform: str = "boj") -> float:
    """최근 30개 고유 문제의 tier 평균 — 성장에 따라 추천 난이도가 올라간다.

    모집단은 platform 으로 명시한다. 지금은 CF 리뷰의 tier 가 항상 0 이라 `tier > 0`
    만으로도 걸러지지만, 이 함수의 기준은 tier 값이 아니라 플랫폼이다.
    """
    round_rank = (
        func.row_number()
        .over(
            partition_by=(Review.platform, Review.problem_reference),
            order_by=Review.created_at.desc(),
        )
        .label("round_rank")
    )
    with open_session() as session:
        subquery = (
            select(Review.tier, Review.created_at, round_rank)
            .where(Review.platform == platform, Review.tier > 0)
            .subquery()
        )
        tiers = session.scalars(
            select(subquery.c.tier)
            .where(subquery.c.round_rank == 1)
            .order_by(subquery.c.created_at.desc())
            .limit(_AVERAGE_TIER_WINDOW)
        ).all()

    if not tiers:
        # 등급 있는 기록이 없을 때의 값. 추천 난이도의 기본값이지 표시값이 아니다 —
        # 호출부는 has_graded_tier() 로 구분한다.
        return 10.0
    return sum(tiers) / len(tiers)


def has_graded_tier(platform: str = "boj") -> bool:
    """등급(tier > 0)이 있는 그 플랫폼 리뷰가 하나라도 있는지."""
    with open_session() as session:
        return (
            session.scalar(select(Review.id).where(Review.platform == platform, Review.tier > 0).limit(1)) is not None
        )


def get_average_codeforces_rating() -> float:
    """최근 30개 고유 문제 중 **레이팅 있는** 최신 회차의 CF 레이팅 평균 — get_average_tier 와
    동일한 윈도우(static/js/recommend.js 라벨과 일치)."""
    round_rank = (
        func.row_number()
        .over(partition_by=Review.problem_reference, order_by=Review.created_at.desc())
        .label("round_rank")
    )
    with open_session() as session:
        subquery = select(Review.tier_name, Review.created_at, round_rank).where(*_CODEFORCES_RATED).subquery()
        tier_names = session.scalars(
            select(subquery.c.tier_name)
            .where(subquery.c.round_rank == 1)
            .order_by(subquery.c.created_at.desc())
            .limit(_AVERAGE_TIER_WINDOW)
        ).all()

    ratings = [rating for rating in map(parse_codeforces_rating, tier_names) if rating]
    return sum(ratings) / len(ratings) if ratings else 1200.0


def has_codeforces_rating() -> bool:
    """파싱 가능한 레이팅이 있는 CF 리뷰가 하나라도 있는지."""
    with open_session() as session:
        return session.scalar(select(Review.id).where(*_CODEFORCES_RATED).limit(1)) is not None


def parse_codeforces_rating(tier_name: str) -> int | None:
    rating = (tier_name or "").removeprefix("Codeforces ")
    return int(rating) if rating.isdigit() else None


def get_tier_history(platform: str) -> list:
    """성장 곡선용 — 난이도 있는 문제의 첫 등장 한 점씩, created_at 오름차순.

    `level` 은 백준 티어(1~30), Codeforces 레이팅, LeetCode 난이도(1~3)다.
    첫 등장을 남긴다. 마지막 회차를 남기면 재제출이 그 점을 오늘로 옮겨 지난 구간의
    곡선이 소급해서 바뀐다.
    """
    rows = _read_first_rounds(platform)
    if platform == "codeforces":
        # 레이팅은 라벨("Codeforces 1400")에만 있다. 숫자가 아닌 라벨은 뺀다.
        ratings = [parse_codeforces_rating(row["tier_name"]) for row in rows]
        return [{**row, "level": rating} for row, rating in zip(rows, ratings, strict=True) if rating]
    return [{**row, "level": row["tier"]} for row in rows]


def _read_first_rounds(platform: str) -> list:
    """난이도 있는 문제마다 첫 회차 행 하나씩, created_at 오름차순."""
    has_level = _CODEFORCES_RATED if platform == "codeforces" else (Review.platform == platform, Review.tier > 0)
    round_rank = (
        func.row_number()
        .over(partition_by=(Review.platform, Review.problem_reference), order_by=Review.created_at.asc())
        .label("round_rank")
    )
    ranked = (
        select(
            Review.problem_id,
            Review.platform,
            Review.problem_reference,
            Review.title,
            Review.tier,
            Review.tier_name,
            Review.created_at,
            round_rank,
        )
        .where(*has_level)
        .subquery()
    )
    with open_session() as session:
        return (
            session.execute(
                select(
                    ranked.c.problem_id,
                    ranked.c.platform,
                    ranked.c.problem_reference,
                    ranked.c.title,
                    ranked.c.tier,
                    ranked.c.tier_name,
                    ranked.c.created_at,
                )
                .where(ranked.c.round_rank == 1)
                .order_by(ranked.c.created_at.asc())
            )
            .mappings()
            .all()
        )
