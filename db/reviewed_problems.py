"""문제 단위로 본 리뷰 기록 — 문제마다 접은 목록과 개수, 한 문제의 모든 회차."""

import json

from sqlalchemy import and_, distinct, func, select

from db.connection import open_session
from db.normalize import normalize_common_row
from db.paging import DEFAULT_PAGE_SIZE, clamp_paging_bounds
from db.search_filter import build_search_filter
from db.tables import ProblemMark, Review


def get_problems_grouped(
    query: str = "",
    platform: str = "",
    tier_min: int | None = None,
    tier_max: int | None = None,
    efficiency: str = "",
    sort: str = "recent",
    page: int = 1,
    per_page: int = DEFAULT_PAGE_SIZE,
    tag: str = "",
    favorites_only: bool = False,
) -> dict:
    """문제 단위로 접은 리뷰 기록 **한 페이지**. `{"problems": [...], "total": N}`.

    필터·정렬·페이지를 전부 SQL 에서 한다. 전 행을 파이썬으로 끌어와 접으면 응답 크기와
    메모리가 리뷰 수에 비례해 자란다. 난이도 그룹(bronze/silver/…)은 호출부가 tier_min/tier_max 로 풀어서 보낸다.
    """
    page, per_page = clamp_paging_bounds(page, per_page)
    ranked = _build_ranked_reviews()
    select_statement = _filter_latest_rounds(ranked, query, platform, tier_min, tier_max, efficiency, tag)
    if favorites_only:
        select_statement = select_statement.where(ProblemMark.is_favorite == 1)
    order = {
        "oldest": (ranked.c.last_submitted.asc(), ranked.c.problem_reference.asc()),
        "tier_desc": (ranked.c.tier.desc(), ranked.c.problem_reference.asc()),
        "tier_asc": (ranked.c.tier.asc(), ranked.c.problem_reference.asc()),
        # 번호순은 problem_id(정수)로 — problem_reference 는 문자열이라 `1000` 이 `999` 보다 앞선다.
        "problem_id_asc": (ranked.c.problem_id.asc(), ranked.c.problem_reference.asc()),
    }.get(sort, (ranked.c.last_submitted.desc(), ranked.c.problem_reference.asc()))

    has_filter = bool(
        platform or efficiency or tag or favorites_only or query.strip() or tier_min is not None or tier_max is not None
    )
    with open_session() as session:
        if has_filter:
            # 필터는 최신 회차의 값에 걸린다 — DISTINCT 로 세면 수가 달라진다.
            total = session.scalar(select(func.count()).select_from(select_statement.subquery()))
        else:
            # 필터가 없으면 문제 수가 곧 전체 수다 — 싼 DISTINCT 로 센다.
            total = session.scalar(select(func.count(distinct(Review.platform + ":" + Review.problem_reference))))
        rows = (
            session.execute(select_statement.order_by(*order).limit(per_page).offset((page - 1) * per_page))
            .mappings()
            .all()
        )

    problems = []
    for row in rows:
        item = {key: value for key, value in row.items() if key != "round_rank"}
        item["is_favorite"] = bool(item["is_favorite"])
        problems.append(normalize_common_row(item))
    return {"problems": problems, "total": total or 0}


def count_problems_by_efficiency(
    query: str = "", platform: str = "", tier_min: int | None = None, tier_max: int | None = None, tag: str = ""
) -> dict[str, int]:
    """조건에 맞는 문제를 최신 판정마다 센 수. 즐겨찾기한 문제 수는 `favorites` 에 따로 담는다."""
    rounds = _filter_latest_rounds(_build_ranked_reviews(), query, platform, tier_min, tier_max, "", tag).subquery()
    with open_session() as session:
        rows = session.execute(
            select(rounds.c.last_efficiency, func.count(), func.sum(rounds.c.is_favorite)).group_by(
                rounds.c.last_efficiency
            )
        ).all()
    counts = {efficiency: count for efficiency, count, _ in rows}
    return {**counts, "favorites": int(sum(favorite_count for _, _, favorite_count in rows))}


def get_reviews_by_problem(platform: str, problem_reference: str) -> list:
    """한 문제의 모든 회차를 최근 것부터. 코드와 본문까지 담는다."""
    with open_session() as session:
        rows = (
            session.execute(
                select(
                    Review.id,
                    Review.problem_id,
                    Review.platform,
                    Review.problem_reference,
                    Review.title,
                    Review.tier,
                    Review.tier_name,
                    Review.tags,
                    Review.code,
                    Review.efficiency,
                    Review.complexity,
                    Review.space_complexity,
                    Review.better_algorithm,
                    Review.strengths,
                    Review.weaknesses,
                    Review.feedback,
                    Review.language,
                    Review.problem_statement,
                    Review.solve_seconds,
                    Review.created_at,
                )
                .where(Review.platform == platform, Review.problem_reference == problem_reference)
                .order_by(Review.created_at.desc())
            )
            .mappings()
            .all()
        )
    result = [dict(row) for row in rows]
    for row in result:
        _normalize_review_row(row)
    return result


def _build_ranked_reviews():
    """문제별 최신 회차 순위(round_rank)·회차 수·마지막 제출 시각을 붙인 리뷰 서브쿼리."""
    # (platform, problem_reference) 로 묶는다 — 재제출 사이 제목/태그가 바뀌어도 한 문제다.
    partition = (Review.platform, Review.problem_reference)
    latest = func.row_number().over(partition_by=partition, order_by=Review.created_at.desc()).label("round_rank")
    round_count = func.count().over(partition_by=partition).label("submission_count")
    last_at = func.max(Review.created_at).over(partition_by=partition).label("last_submitted")

    return select(
        Review.problem_id,
        Review.platform,
        Review.problem_reference,
        Review.title,
        Review.tier,
        Review.tier_name,
        Review.tags,
        Review.efficiency.label("last_efficiency"),
        Review.complexity,
        latest,
        round_count,
        last_at,
    ).subquery()


def _filter_latest_rounds(
    ranked, query: str, platform: str, tier_min: int | None, tier_max: int | None, efficiency: str, tag: str
):
    """문제별 최신 회차만 남기고 메모·즐겨찾기를 붙여 필터를 건 select."""
    select_statement = (
        select(
            ranked,
            func.coalesce(ProblemMark.note, "").label("note"),
            func.coalesce(ProblemMark.is_favorite, 0).label("is_favorite"),
        )
        .outerjoin(
            ProblemMark,
            and_(
                ProblemMark.platform == ranked.c.platform,
                ProblemMark.problem_reference == ranked.c.problem_reference,
            ),
        )
        .where(ranked.c.round_rank == 1)
    )
    if platform:
        select_statement = select_statement.where(ranked.c.platform == platform.strip().lower())
    if tier_min is not None:
        select_statement = select_statement.where(ranked.c.tier >= tier_min)
    if tier_max is not None:
        select_statement = select_statement.where(ranked.c.tier <= tier_max)
    if efficiency:
        select_statement = select_statement.where(ranked.c.last_efficiency == efficiency)
    if tag:
        # tags 는 JSON 목록 문자열이라 따옴표까지 맞춘다 — 'dp' 가 'dp_tree' 에 걸리지 않는다.
        select_statement = select_statement.where(
            ranked.c.tags.contains(json.dumps(tag, ensure_ascii=False), autoescape=True)
        )
    if (query or "").strip():
        select_statement = select_statement.where(
            build_search_filter((ranked.c.title, ranked.c.problem_reference, ranked.c.tags), query)
        )
    return select_statement


def _normalize_review_row(row: dict) -> dict:
    """리뷰 상세 행의 JSON 리스트 컬럼을 파싱한다.

    strengths/weaknesses 를 select 한 행에만 쓴다 — 목록 응답에 쓰면 빈 리스트가 주입된다.
    """
    normalize_common_row(row)

    for key in ("strengths", "weaknesses"):
        value = row.get(key)
        # 옛 행에는 문자열 "null" 이 남아 있을 수 있다.
        row[key] = json.loads(value or "[]") if isinstance(value, str) else (value or [])
    return row
