"""solved_history 테이블 CRUD — 다른 사이트에서 가져온 풀이 기록."""

import json

from sqlalchemy import case, delete, func, inspect, or_, select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.normalize import normalize_common_row
from db.paging import DEFAULT_PAGE_SIZE, clamp_paging_bounds
from db.search_filter import build_search_filter
from db.tables import SolvedHistory
from timestamps import get_utc_now_iso


def _read_column_values(solved: SolvedHistory) -> dict:
    return {attribute.key: getattr(solved, attribute.key) for attribute in inspect(SolvedHistory).column_attrs}


def save_solved_problem(
    problem_id: int,
    title: str,
    tier: int,
    tags: list,
    code: str = "",
    language: str = "",
    platform: str = "boj",
    problem_reference: str | None = None,
    tier_name: str = "",
    imported_at: str = "",
    solved_at: str = "",
) -> None:
    """가져온 기록 하나를 넣는다. 이미 있으면 먼저 저장된 값을 그대로 둔다. imported_at 이 비면 지금 시각이다."""
    platform = (platform or "boj").strip().lower()
    problem_reference = (problem_reference or str(problem_id)).strip()
    with open_session() as session:
        if session.get(SolvedHistory, {"platform": platform, "problem_reference": problem_reference}) is not None:
            return  # (platform, problem_reference) 중복 — 최초 값 유지
        session.add(
            SolvedHistory(
                problem_id=problem_id,
                platform=platform,
                problem_reference=problem_reference,
                title=title,
                tier=tier,
                tier_name=tier_name,
                tags=json.dumps(tags, ensure_ascii=False),
                code=code,
                language=language,
                imported_at=imported_at or get_utc_now_iso(),
                solved_at=solved_at,
            )
        )
        try:
            session.commit()
        except IntegrityError:
            session.rollback()  # 동시 삽입 경합 — 이미 존재하면 무시


def fill_missing_solved_values(platform: str, submissions: list[dict]) -> None:
    """이미 가져온 기록의 빈 자리(푼 시각, 코드)만 다시 가져온 값으로 채운다. 들어 있는 값은 덮지 않는다.

    키 없이 가져온 기록은 코드가 비어 있다 — 나중에 키를 넣고 다시 가져오면 채워진다.
    """
    submission_by_reference = {submission["problem_reference"]: submission for submission in submissions}
    with open_session(commit=True) as session:
        incomplete = session.scalars(
            select(SolvedHistory).where(
                SolvedHistory.platform == platform, or_(SolvedHistory.solved_at == "", SolvedHistory.code == "")
            )
        )
        for solved in incomplete:
            submission = submission_by_reference.get(solved.problem_reference)
            if submission is None:
                continue
            solved.solved_at = solved.solved_at or submission["solved_at"]
            if not solved.code and submission["code"]:
                solved.code = submission["code"]
                solved.language = submission["language"]


def claim_solved_problem(platform: str, problem_reference: str) -> dict | None:
    """가져온 기록 하나를 **선점**한다 — 성공하면 그 행을 돌려주고 표에서 지운다.

    선점에 실패하면(다른 요청이 먼저 집었거나 원래 없다) None 이다. 리뷰가 실패하면
    호출부가 `save_solved_problem` 으로 되돌린다.
    """
    platform = (platform or "boj").strip().lower()
    problem_reference = str(problem_reference).strip()
    with open_session(commit=True) as session:
        # RETURNING 으로 조회와 삭제를 한 문장에 묶는다 — 나누면 여러 요청이 전부 조회를
        # 통과해 각자 유료 LLM 호출을 한다. SQLite 3.35+ 와 PostgreSQL 모두 DELETE ... RETURNING 을 지원한다.
        row = (
            session.execute(
                delete(SolvedHistory)
                .where(SolvedHistory.platform == platform, SolvedHistory.problem_reference == problem_reference)
                .returning(*SolvedHistory.__table__.columns)
            )
            .mappings()
            .first()
        )
    if row is None:
        return None
    return normalize_common_row(dict(row))


def clear_solved_history() -> None:
    """가져온 기록을 모두 지운다. 리뷰는 남는다."""
    with open_session(commit=True) as session:
        session.execute(delete(SolvedHistory))


def get_solved_problem(platform: str, problem_reference: str) -> dict | None:
    """코드까지 담은 한 행. 없으면 None."""
    with open_session() as session:
        solved = session.get(SolvedHistory, {"platform": platform, "problem_reference": problem_reference})
        if solved is None:
            return None
        row = _read_column_values(solved)
    return normalize_common_row(row)


def get_solved_history(
    query: str = "",
    platform: str = "",
    tier_min: int | None = None,
    tier_max: int | None = None,
    sort: str = "date-desc",
    page: int = 1,
    per_page: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """가져온 기록 **한 페이지**. `{"problems": [...], "total": N}`.

    필터·정렬·페이지를 SQL 에서 한다. 난이도 그룹은 호출부가 tier_min/tier_max 로 풀어서
    보낸다. `code` 는 싣지 않고 `has_code` 만 준다.
    """
    page, per_page = clamp_paging_bounds(page, per_page)
    select_statement = _filter_solved_history(query, platform, tier_min, tier_max)
    order = {
        "id-asc": (SolvedHistory.problem_id.asc(), SolvedHistory.problem_reference.asc()),
        "id-desc": (SolvedHistory.problem_id.desc(), SolvedHistory.problem_reference.desc()),
        "tier-desc": (SolvedHistory.tier.desc(), SolvedHistory.problem_reference.asc()),
        "tier-asc": (SolvedHistory.tier.asc(), SolvedHistory.problem_reference.asc()),
    }.get(sort, (SolvedHistory.imported_at.desc(), SolvedHistory.problem_reference.asc()))

    with open_session() as session:
        total = session.scalar(select(func.count()).select_from(select_statement.subquery()))
        rows = (
            session.execute(select_statement.order_by(*order).limit(per_page).offset((page - 1) * per_page))
            .mappings()
            .all()
        )

    problems = []
    for row in rows:
        item = dict(row)
        normalize_common_row(item)
        item["has_code"] = bool(item["has_code"])
        problems.append(item)
    return {"problems": problems, "total": total or 0}


def _filter_solved_history(query: str, platform: str, tier_min: int | None, tier_max: int | None):
    """가져온 기록 목록 컬럼(code 대신 has_code)에 필터를 건 select."""
    has_code = case((SolvedHistory.code != "", 1), else_=0).label("has_code")

    select_statement = select(
        SolvedHistory.problem_id,
        SolvedHistory.platform,
        SolvedHistory.problem_reference,
        SolvedHistory.title,
        SolvedHistory.tier,
        SolvedHistory.tier_name,
        SolvedHistory.language,
        SolvedHistory.imported_at,
        SolvedHistory.solved_at,
        has_code,
    )
    if platform:
        select_statement = select_statement.where(SolvedHistory.platform == platform.strip().lower())
    if tier_min is not None:
        select_statement = select_statement.where(SolvedHistory.tier >= tier_min)
    if tier_max is not None:
        select_statement = select_statement.where(SolvedHistory.tier <= tier_max)
    if (query or "").strip():
        select_statement = select_statement.where(
            build_search_filter((SolvedHistory.title, SolvedHistory.problem_reference, SolvedHistory.tags), query)
        )
    return select_statement
