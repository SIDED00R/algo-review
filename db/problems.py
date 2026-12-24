"""problems·problem_catalogs 테이블 — 세 사이트의 문제 목록과, 사이트마다 목록을 다시 확인할 시각."""

import json
import logging
from itertools import batched

from sqlalchemy import ColumnElement, and_, case, func, or_, select, tuple_, union_all, update
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.paging import DEFAULT_PAGE_SIZE, clamp_paging_bounds
from db.search_filter import build_search_filter
from db.tables import Problem, ProblemCatalog, Review, SolvedHistory
from definitions.difficulty_levels import build_level_name

logger = logging.getLogger("uvicorn.error")

# 한 트랜잭션에 저장하는 문제 수. 있는 문제를 찾는 SELECT 의 IN 목록 길이기도 하다.
_BATCH_SIZE = 500

SOLVED_STATUS = "solved"
UNSOLVED_STATUS = "unsolved"


# ── 목록 저장 ──


def _save_problem_batch(platform: str, problems: tuple[dict, ...]) -> int:
    added_count = 0
    with open_session(commit=True) as session:
        references = [problem["problem_reference"] for problem in problems]
        stored = {
            row.problem_reference: row
            for row in session.scalars(
                select(Problem).where(Problem.platform == platform, Problem.problem_reference.in_(references))
            )
        }
        for problem in problems:
            reference = problem["problem_reference"]
            values = {
                **problem,
                "tags": json.dumps(problem["tags"], ensure_ascii=False),
                "tag_keys": json.dumps(problem["tag_keys"], ensure_ascii=False),
            }
            if reference not in stored:
                stored[reference] = Problem(platform=platform, **values)
                session.add(stored[reference])
                added_count += 1
                continue
            # 값이 같은 속성은 SQLAlchemy 가 UPDATE 에 넣지 않는다.
            for name, value in values.items():
                setattr(stored[reference], name, value)
    return added_count


def save_problems(platform: str, problems: list[dict]) -> int:
    """목록에 없는 문제는 더하고, 있는 문제는 바뀐 값만 고쳐 쓴다. 새로 더한 수를 돌려준다.

    problems 는 {problem_reference, problem_id, title, level, tags, tag_keys, solved_count} 목록이다.
    """
    added_count = 0
    for batch in batched(problems, _BATCH_SIZE, strict=False):
        try:
            added_count += _save_problem_batch(platform, batch)
        except IntegrityError as e:
            # 처음 수집하는 동안 앱을 열면 둘이 같은 문제를 넣는다. 다시 읽으면 갱신이 된다.
            logger.warning("문제 목록 키 충돌, 다시 저장한다 (시도 1/2): %s", e)
            added_count += _save_problem_batch(platform, batch)
    return added_count


def get_highest_problem_id(platform: str) -> int:
    """저장된 그 사이트의 문제 번호 가운데 가장 큰 값을 돌려준다. 없으면 0."""
    with open_session() as session:
        return session.scalar(select(func.max(Problem.problem_id)).where(Problem.platform == platform)) or 0


def has_problems(platform: str) -> bool:
    """저장된 문제가 하나라도 있는지."""
    with open_session() as session:
        return (
            session.scalar(select(Problem.problem_reference).where(Problem.platform == platform).limit(1)) is not None
        )


def claim_problem_catalog(platform: str, now: str, lease_until: str) -> bool:
    """목록을 확인할 때가 됐으면 이번 차례를 선점하고 True. lease_until 까지는 다른 요청이 선점하지 못한다."""
    try:
        with open_session(commit=True) as session:
            if session.get(ProblemCatalog, platform) is None:
                session.add(ProblemCatalog(platform=platform, next_check_at=lease_until))
                return True
            claimed = session.execute(
                update(ProblemCatalog)
                .where(ProblemCatalog.platform == platform, ProblemCatalog.next_check_at <= now)
                .values(next_check_at=lease_until)
            )
            return claimed.rowcount > 0
    except IntegrityError:
        # 첫 확인을 두 요청이 함께 선점하려 했다. 먼저 넣은 쪽이 확인한다.
        return False


def schedule_problem_catalog(platform: str, next_check_at: str) -> None:
    """다음에 확인할 시각을 덮어쓴다."""
    with open_session(commit=True) as session:
        session.merge(ProblemCatalog(platform=platform, next_check_at=next_check_at))


# ── 찾기 ──


def _build_solved_condition() -> ColumnElement[bool]:
    """리뷰나 가져온 기록이 있는 문제."""
    # 문제마다 EXISTS 로 물으면 PostgreSQL 이 조회마다 JIT 컴파일을 해 느려진다(실측).
    solved = union_all(*[select(table.platform, table.problem_reference) for table in (Review, SolvedHistory)])
    return tuple_(Problem.platform, Problem.problem_reference).in_(solved)


def _build_tag_condition(tag_keys: dict[str, str]) -> ColumnElement[bool]:
    """고른 태그가 달린 문제. tag_keys 는 플랫폼 → 그 사이트의 태그 키이고, JSON 배열 안의 문자열 하나와 통째로 맞춘다."""
    return or_(
        *[
            and_(Problem.platform == platform, Problem.tag_keys.contains(json.dumps(key), autoescape=True))
            for platform, key in tag_keys.items()
        ]
    )


def _is_problem_number(text: str) -> bool:
    """problem_id(32비트 정수 열)와 비교할 수 있는 번호인지. 0 은 번호가 없는 Codeforces 문제의 값이라 뺀다."""
    return text.isascii() and text.isdigit() and len(text) < 10 and int(text) > 0


def _build_word_condition(word: str) -> ColumnElement[bool]:
    """낱말 하나가 제목이나 태그 이름에 들어 있거나, 번호나 태그 키의 앞부분인 문제."""
    conditions = [
        build_search_filter((Problem.title, Problem.tags), word),
        func.lower(Problem.problem_reference).startswith(word, autoescape=True),
        Problem.tag_keys.contains(f'"{word}', autoescape=True),
    ]
    if _is_problem_number(word):
        conditions.append(Problem.problem_id == int(word))
    return or_(*conditions)


def _build_relevance(text: str) -> ColumnElement[int]:
    """검색어와 맞는 정도로 줄 세우는 값. 번호가 같은 문제, 제목이 같은 문제, 제목이 그 말로 시작하는 문제 순이다."""
    title = func.lower(Problem.title)
    number_conditions = [func.lower(Problem.problem_reference) == text]
    if _is_problem_number(text):
        number_conditions.append(Problem.problem_id == int(text))
    return case(
        (or_(*number_conditions), 0),
        (title == text, 1),
        (title.startswith(text, autoescape=True), 2),
        else_=3,
    )


def _build_conditions(
    words: list[str], platform: str, low: int | None, high: int | None, tag_keys: dict[str, str] | None, status: str
) -> list[ColumnElement[bool]]:
    conditions = [_build_word_condition(word) for word in words]
    if platform:
        conditions.append(Problem.platform == platform)
    if low is not None:
        conditions.append(Problem.level >= low)
    if high is not None:
        conditions.append(and_(Problem.level <= high, Problem.level > 0))
    if tag_keys is not None:
        conditions.append(_build_tag_condition(tag_keys))
    if status == SOLVED_STATUS:
        conditions.append(_build_solved_condition())
    elif status == UNSOLVED_STATUS:
        conditions.append(~_build_solved_condition())
    return conditions


def search_problems(
    *,
    words: list[str],
    platform: str = "",
    low: int | None = None,
    high: int | None = None,
    tag_keys: dict[str, str] | None = None,
    status: str = "",
    page: int = 1,
    per_page: int = DEFAULT_PAGE_SIZE,
) -> dict:
    """조건에 맞는 문제 한 페이지. `{"problems": [...], "total": N, "solved_total": M}`.

    많이 푼 문제부터 보이되 사이트를 번갈아 놓는다. 풀이 수의 자릿수가 사이트마다 달라
    그대로 줄 세우면 LeetCode 만 앞에 온다.
    """
    page, per_page = clamp_paging_bounds(page, per_page)
    conditions = _build_conditions(words, platform, low, high, tag_keys, status)
    relevance = [_build_relevance(" ".join(words))] if words else []
    rank = func.row_number().over(
        partition_by=(Problem.platform, *relevance),
        order_by=(Problem.solved_count.desc(), Problem.problem_reference),
    )
    with open_session() as session:
        total, solved_total = session.execute(
            select(func.count(), func.sum(case((_build_solved_condition(), 1), else_=0)))
            .select_from(Problem)
            .where(*conditions)
        ).one()
        rows = session.scalars(
            select(Problem)
            .where(*conditions)
            .order_by(*relevance, rank, Problem.platform)
            .limit(per_page)
            .offset((page - 1) * per_page)
        ).all()
        problems = _add_records(session, [_serialize_problem(row) for row in rows])
    return {"problems": problems, "total": total, "solved_total": solved_total or 0}


def get_problem(platform: str, reference: str) -> dict | None:
    """그 번호의 문제. LeetCode 는 slug 대신 문제 번호로도 찾는다."""
    condition = Problem.problem_reference == reference
    if platform == "leetcode" and _is_problem_number(reference):
        condition = Problem.problem_id == int(reference)
    with open_session() as session:
        row = session.scalar(select(Problem).where(Problem.platform == platform, condition))
        return _serialize_problem(row) if row is not None else None


def pick_random_problem(
    *,
    words: list[str],
    platform: str = "",
    low: int | None = None,
    high: int | None = None,
    tag_keys: dict[str, str] | None = None,
    status: str = "",
) -> dict | None:
    """조건에 맞는 문제 하나를 무작위로 뽑는다. 조건은 search_problems 와 같다. 없으면 None."""
    conditions = _build_conditions(words, platform, low, high, tag_keys, status)
    with open_session() as session:
        row = session.scalar(select(Problem).where(*conditions).order_by(func.random()).limit(1))
        return _serialize_problem(row) if row is not None else None


def get_unsolved_problems(platform: str, tag_key: str, low: int, high: int, limit: int) -> list[dict]:
    """그 태그와 난이도의 안 푼 문제를 많이 푼 순서로 limit 개."""
    conditions = _build_conditions([], platform, low, high, {platform: tag_key}, UNSOLVED_STATUS)
    with open_session() as session:
        rows = session.scalars(
            select(Problem)
            .where(*conditions)
            .order_by(Problem.solved_count.desc(), Problem.problem_reference)
            .limit(limit)
        ).all()
        return [_serialize_problem(row) for row in rows]


def _serialize_problem(problem: Problem) -> dict:
    # Codeforces 는 화면과 기록이 모두 레이팅으로 난이도를 읽고 tier 는 0 이다.
    is_codeforces = problem.platform == "codeforces"
    return {
        "platform": problem.platform,
        "problem_reference": problem.problem_reference,
        "problem_id": problem.problem_id,
        "title": problem.title,
        "tier": 0 if is_codeforces else problem.level,
        "rating": problem.level if is_codeforces else 0,
        "tier_name": build_level_name(problem.platform, problem.level),
        "tags": json.loads(problem.tags),
    }


def _add_records(session, problems: list[dict]) -> list[dict]:
    """문제마다 가장 최근 리뷰의 판정(efficiency)과 푼 적이 있는지(is_solved)를 붙인다."""
    keys: dict[str, list[str]] = {}
    for problem in problems:
        keys.setdefault(problem["platform"], []).append(problem["problem_reference"])

    def build_key_condition(table) -> ColumnElement[bool]:
        return or_(
            *[
                and_(table.platform == platform, table.problem_reference.in_(references))
                for platform, references in keys.items()
            ]
        )

    if not problems:
        return []
    # 같은 문제는 뒤에 읽은(나중에 낸) 회차가 앞의 것을 덮는다.
    efficiencies = {
        (platform, reference): efficiency
        for platform, reference, efficiency in session.execute(
            select(Review.platform, Review.problem_reference, Review.efficiency)
            .where(build_key_condition(Review))
            .order_by(Review.created_at)
        )
    }
    imported = set(
        session.execute(
            select(SolvedHistory.platform, SolvedHistory.problem_reference).where(build_key_condition(SolvedHistory))
        ).tuples()
    )
    for problem in problems:
        key = (problem["platform"], problem["problem_reference"])
        problem["efficiency"] = efficiencies.get(key, "")
        problem["is_solved"] = key in efficiencies or key in imported
    return problems
