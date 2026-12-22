import json
import logging
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from sqlalchemy import and_, delete, distinct, func, select, update
from sqlalchemy.exc import DBAPIError, IntegrityError

from db.connection import open_session
from db.normalize import normalize_common_row
from db.paging import DEFAULT_PAGE_SIZE, build_search_filter, clamp_paging_bounds
from db.tables import ProblemMark, Review, SavedProblem, SolvedHistory, TagStatistic
from timestamps import get_utc_now_iso

logger = logging.getLogger("uvicorn.error")


PENDING_EFFICIENCY = "pending"
"""LLM 리뷰 없이 등록한 행의 효율성 마커. 판정이 없어 태그 통계에서 제외된다."""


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


def _bump_tag_statistics(session, tags: list, efficiency: str) -> None:
    """태그별 good/poor 카운트를 누적한다. BOJ 첫 리뷰에서만 호출한다.

    없는 태그는 savepoint 안에서 만든다 — PK 중복이 바깥 트랜잭션을 롤백시키면 안 된다.
    """
    for tag in tags:
        statistic = session.get(TagStatistic, tag)
        if statistic is None:
            try:
                with session.begin_nested():
                    statistic = TagStatistic(tag=tag, good_count=0, poor_count=0, total_count=0)
                    session.add(statistic)
                    session.flush()
            except IntegrityError:
                # 다른 트랜잭션이 먼저 만들었다 — 그 행을 읽어 이어서 센다.
                session.expunge_all()
                statistic = session.get(TagStatistic, tag)
                if statistic is None:
                    # 커밋되지 않은 상대의 INSERT 였다면 여기서도 안 보인다.
                    # 건너뛴다 — 60초 주기 전면 재계산이 맞춘다.
                    logger.info("tag_statistics 동시 생성 경합 — 재계산이 맞춘다 (tag=%s)", tag)
                    continue
        statistic.total_count += 1
        if efficiency == "good":
            statistic.good_count += 1
        else:
            statistic.poor_count += 1


def _count_judged_reviews(session, platform: str, problem_reference: str) -> int:
    """그 문제의 판정이 있는(대기 행이 아닌) 리뷰 수."""
    return session.scalar(
        select(func.count())
        .select_from(Review)
        .where(
            Review.platform == platform,
            Review.problem_reference == problem_reference,
            Review.efficiency != PENDING_EFFICIENCY,
        )
    )


def save_review(
    problem_id: int,
    title: str,
    tier: int,
    tags: list,
    code: str,
    feedback: str,
    efficiency: str,
    complexity: str = "",
    space_complexity: str = "",
    better_algorithm: str = "",
    strengths: list | None = None,
    weaknesses: list | None = None,
    platform: str = "boj",
    problem_reference: str | None = None,
    tier_name: str = "",
    language: str = "",
    problem_statement: str = "",
    solve_seconds: int = 0,
    solved_at: str = "",
) -> None:
    """제출 회차 하나를 쌓는다. 이 문제를 '나중에 풀기'에 담아 뒀으면 함께 뺀다."""
    tags = tags or []
    strengths = strengths or []
    weaknesses = weaknesses or []
    platform = (platform or "boj").strip().lower()
    problem_reference = (problem_reference or str(problem_id)).strip()

    with open_session(commit=True) as session:
        # 대기 행은 첫 제출 판정에서 뺀다(update_pending_review 의 기준과 같아야 한다).
        is_first_submission = _count_judged_reviews(session, platform, problem_reference) == 0

        session.add(
            Review(
                problem_id=problem_id,
                platform=platform,
                problem_reference=problem_reference,
                title=title,
                tier=tier,
                tier_name=tier_name,
                # NOT NULL 컬럼은 `or ""` — 호출부의 None 이 IntegrityError 가 된다.
                tags=json.dumps(tags, ensure_ascii=False),
                code=code,
                feedback=feedback or "",
                efficiency=efficiency,
                complexity=complexity or "",
                space_complexity=space_complexity or "",
                better_algorithm=better_algorithm or "",
                strengths=json.dumps(strengths, ensure_ascii=False),
                weaknesses=json.dumps(weaknesses, ensure_ascii=False),
                language=language or "",
                problem_statement=problem_statement or "",
                solve_seconds=solve_seconds,
                solved_at=solved_at or "",
                created_at=get_utc_now_iso(),
            )
        )
        session.execute(
            delete(SavedProblem).where(
                SavedProblem.platform == platform, SavedProblem.problem_reference == problem_reference
            )
        )

        # tag_stats 는 BOJ 첫 제출에서만, 판정이 있는 행만 집계한다.
        if is_first_submission and platform == "boj" and efficiency != PENDING_EFFICIENCY:
            _bump_tag_statistics(session, tags, efficiency)


def update_pending_review(platform: str, problem_reference: str, result: dict, *, review_id: int) -> bool:
    """`review_id` 회차를 리뷰 결과로 채운다. 그 행이 대기 상태가 아니면 False.

    대상은 호출부가 지정한다 — 여기서 "최신 대기 행" 을 찾으면 다른 회차에 결과가 붙는다.
    행을 새로 쌓지 않으므로 제출 회차는 늘지 않는다. 이 문제의 첫 리뷰면 tag_statistics 도 센다.
    """
    platform = (platform or "boj").strip().lower()
    problem_reference = (problem_reference or "").strip()

    efficiency = result["efficiency"]
    with open_session(commit=True) as session:
        # UPDATE 보다 먼저 센다 — 뒤면 방금 채운 자기 행이 포함된다.
        reviewed_before = _count_judged_reviews(session, platform, problem_reference)

        claimed = session.execute(
            update(Review)
            .where(
                Review.id == review_id,
                Review.platform == platform,
                Review.problem_reference == problem_reference,
                # 선점 조건 — 동시 요청 중 한쪽만 rowcount 1 을 받는다.
                Review.efficiency == PENDING_EFFICIENCY,
            )
            .values(
                efficiency=efficiency,
                # `.get(k, default)` 대신 `or ""` — 값이 null 이면 default 가 적용되지 않는다.
                complexity=result.get("complexity") or "",
                space_complexity=result.get("space_complexity") or "",
                better_algorithm=result.get("better_algorithm") or "",
                feedback=result.get("feedback") or "",
                # 리스트도 `or []` 로 통일한다 — json.dumps(None) 은 IntegrityError 없이
                # 문자열 "null" 을 만들어 통과하고, 읽을 때 None 이 되어 API 가 null 을 내보낸다.
                strengths=json.dumps(result.get("strengths") or [], ensure_ascii=False),
                weaknesses=json.dumps(result.get("weaknesses") or [], ensure_ascii=False),
            )
        ).rowcount
        if not claimed:
            return False

        if platform == "boj" and reviewed_before == 0:
            tags = session.scalar(select(Review.tags).where(Review.id == review_id))
            _bump_tag_statistics(session, json.loads(tags), efficiency)
        return True


def get_stored_problem_statement(platform: str, problem_reference: str) -> str:
    """그 문제의 회차 중 비어 있지 않은 가장 최근 본문.

    problem_statement 는 회차마다 저장되지만 의미는 문제의 속성이다.
    """
    platform = (platform or "boj").strip().lower()
    with open_session() as session:
        return (
            session.scalar(
                select(Review.problem_statement)
                .where(
                    Review.platform == platform,
                    Review.problem_reference == str(problem_reference).strip(),
                    Review.problem_statement != "",
                )
                .order_by(Review.created_at.desc())
                .limit(1)
            )
            or ""
        )


def refresh_unresolved_problem_metadata(problem_id: int, information: dict) -> int:
    """자리표시 메타로 저장된 BOJ 행을 실제 문제 메타로 갱신하고 갱신한 행 수를 돌려준다.

    자리표시 행은 제목이 "문제 {번호}", 티어 0, 태그 없음이다(solved.ac 장애 중 저장).
    제목·티어·태그만 갱신한다 — 코드·판정·피드백은 제출의 속성이라 건드리지 않는다.
    """
    placeholder = f"문제 {problem_id}"
    tags_json = json.dumps(information.get("tags") or [], ensure_ascii=False)
    with open_session(commit=True) as session:
        return session.execute(
            update(Review)
            .where(
                Review.platform == "boj", Review.problem_id == problem_id, Review.title == placeholder, Review.tier == 0
            )
            .values(
                title=information["title"],
                tier=information["tier"],
                tier_name=information.get("tier_name") or "",
                tags=tags_json,
            )
        ).rowcount


def _pick_first_judged_rows(rows: list) -> list:
    """문제당 첫 판정 행만 남긴다. 입력은 created_at 오름차순이어야 한다.

    기준은 첫 non-pending 행 — `_bump_tag_statistics` 호출부와 같다.
    """
    seen = set()
    firsts = []
    for row in rows:
        if row.get("efficiency") == PENDING_EFFICIENCY:
            continue
        if row["problem_reference"] in seen:
            continue
        seen.add(row["problem_reference"])
        firsts.append(row)
    return firsts


def _count_first_submission_tags(session, platform: str) -> dict:
    """한 플랫폼의 리뷰에서 문제당 첫 판정 행만 세어 태그별 good/poor 를 만든다."""
    rows = (
        session.execute(
            select(Review.problem_reference, Review.tags, Review.efficiency)
            .where(Review.platform == platform, Review.efficiency != PENDING_EFFICIENCY)
            .order_by(Review.created_at.asc())
        )
        .mappings()
        .all()
    )
    return _tally_tag_efficiency(_pick_first_judged_rows([dict(row) for row in rows]))


# 전면 재계산 주기. 그 사이는 `_bump_tag_statistics` 가 증분으로 메우므로 표는 최대 이만큼
# 뒤처진다.
_TAG_STATISTICS_RECONCILE_SECONDS = 60
# 표가 비어 있을 때만 이만큼 기다린다.
_TAG_STATISTICS_LOCK_WAIT_SECONDS = 5


@dataclass
class _ReconcileState:
    """이 프로세스가 마지막으로 전면 재계산한 때(time.monotonic). lock 은 쿨다운 확인과 갱신 사이를 보호한다."""

    lock: threading.Lock = field(default_factory=threading.Lock)
    reconciled_at: float | None = None

    def is_recent(self, now: float) -> bool:
        return self.reconciled_at is not None and now - self.reconciled_at < _TAG_STATISTICS_RECONCILE_SECONDS


_tag_statistics_state = _ReconcileState()


def reset_tag_statistics_rebuild_flag() -> None:
    """프로세스 로컬 재계산 쿨다운을 되돌린다. 테스트에서 DB 를 갈아끼울 때 쓴다."""
    _tag_statistics_state.reconciled_at = None


def _reconcile_tag_statistics() -> None:
    """tag_stats 를 reviews 에서 통째로 다시 계산해 덮어쓴다.

    tag_stats 는 `_count_first_submission_tags(session, "boj")` 의 캐시다. 증분 갱신은
    리뷰 저장 경로만 지나가므로 백필·직접 INSERT 로 들어온 행이 빠져 **부분적으로 틀린**
    상태가 될 수 있다. 전면 재계산은 어떤 상태에서 시작하든 정답으로 수렴한다.
    """
    with open_session(commit=True) as session:
        counts = _count_first_submission_tags(session, "boj")
        # tag 순으로 읽는다 — 아래 delete 순서가 실행마다 같아진다.
        existing = {row.tag: row for row in session.scalars(select(TagStatistic).order_by(TagStatistic.tag)).all()}
        for tag, count in counts.items():
            row = existing.pop(tag, None)
            if row is None:
                session.add(
                    TagStatistic(
                        tag=tag,
                        good_count=count["good_count"],
                        poor_count=count["poor_count"],
                        total_count=count["total_count"],
                    )
                )
            else:
                row.good_count = count["good_count"]
                row.poor_count = count["poor_count"]
                row.total_count = count["total_count"]
        for row in existing.values():
            # reviews 에서 사라진 태그의 잔재를 지운다.
            session.delete(row)


def _read_tag_statistics() -> list:
    with open_session() as session:
        return [
            {
                "tag": statistic.tag,
                "good_count": statistic.good_count,
                "poor_count": statistic.poor_count,
                "total_count": statistic.total_count,
            }
            for statistic in session.scalars(select(TagStatistic).order_by(TagStatistic.total_count.desc())).all()
        ]


def get_tag_statistics() -> list:
    """BOJ 태그별 good/poor 집계.

    tag_stats 는 `_bump_tag_statistics` 가 증분으로 채우는 비정규화 표다. 그 경로를 타지 않고
    들어온 행(백필·직접 INSERT)은 빠져 있다. 이 경로가 주기적으로 전면 재계산한다.
    """
    state = _tag_statistics_state
    rows = _read_tag_statistics()
    # 재계산은 한 번에 하나만 돈다. 표가 차 있으면 기다리지 않고, 비어 있으면
    # _TAG_STATISTICS_LOCK_WAIT_SECONDS 만큼 기다린다.
    if rows:
        acquired = state.lock.acquire(blocking=False)
    else:
        acquired = state.lock.acquire(timeout=_TAG_STATISTICS_LOCK_WAIT_SECONDS)
    if not acquired:
        return rows
    try:
        now = time.monotonic()
        if state.is_recent(now):
            # 대기 중 다른 스레드가 채웠을 수 있다 — 지금 값을 읽는다.
            return _read_tag_statistics()
        try:
            _reconcile_tag_statistics()
        except DBAPIError as e:
            # 재계산은 멱등이라 다음 주기가 맞춘다. OperationalError 도 DBAPIError 라
            # 버리지 않고 남긴다.
            logger.warning("tag_statistics 재계산 실패 — 다음 주기에 다시 맞춘다: %s", e)
        state.reconciled_at = now
    finally:
        state.lock.release()
    return _read_tag_statistics()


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


def _tally_tag_efficiency(rows: list) -> dict:
    """행 목록을 태그별로 순회해 good/poor/total 카운트를 누적한 dict를 반환."""
    counts: dict[str, dict] = {}
    for row in rows:
        efficiency = row["efficiency"]
        if efficiency == PENDING_EFFICIENCY:
            continue  # 리뷰 대기 행은 good/poor 판정이 없다
        tags = json.loads(row["tags"]) if isinstance(row["tags"], str) else (row["tags"] or [])
        for tag in tags:
            if tag not in counts:
                counts[tag] = {"tag": tag, "good_count": 0, "poor_count": 0, "total_count": 0}
            counts[tag]["total_count"] += 1
            if efficiency == "good":
                counts[tag]["good_count"] += 1
            else:
                counts[tag]["poor_count"] += 1
    return counts


def get_platform_tag_statistics(platform: str) -> list:
    """그 플랫폼 리뷰 전 회차의 태그별 판정 집계. BOJ 는 첫 판정 행만 세는 tag_stats
    테이블(get_tag_statistics)을 따로 쓴다."""
    with open_session() as session:
        rows = [
            dict(row)
            for row in session.execute(select(Review.tags, Review.efficiency).where(Review.platform == platform))
            .mappings()
            .all()
        ]

    counts = _tally_tag_efficiency(rows)
    return sorted(counts.values(), key=lambda count: count["total_count"], reverse=True)


_AVERAGE_TIER_WINDOW = 30  # UI 표시("최근 30개")와 일치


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


# 'Codeforces N' 라벨이 붙은 CF 리뷰 행의 술어. has_codeforces_rating() 과 get_average_codeforces_rating() 이 공유한다.
_CODEFORCES_RATED = (
    Review.platform == "codeforces",
    Review.tier_name.like("Codeforces %"),
    Review.tier_name != "Codeforces Unrated",
)


def has_codeforces_rating() -> bool:
    """파싱 가능한 레이팅이 있는 CF 리뷰가 하나라도 있는지."""
    with open_session() as session:
        return session.scalar(select(Review.id).where(*_CODEFORCES_RATED).limit(1)) is not None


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
    메모리가 리뷰 수에 비례해 자란다. 화면은 한 번에 20건만 보여준다.

    난이도 그룹(bronze/silver/…)의 정의는 **프론트에 한 벌만** 둔다 — 호출부가 그 경계를
    tier_min/tier_max 로 풀어서 보낸다. 서버가 같은 표를 또 가지면 두 벌이 갈린다.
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
        "pid_asc": (ranked.c.problem_id.asc(), ranked.c.problem_reference.asc()),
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
    return {**counts, "favorites": int(sum(favorites for _, _, favorites in rows))}


def _build_ranked_reviews():
    """문제별 최신 회차 순위(round_rank)·회차 수·마지막 제출 시각을 붙인 리뷰 서브쿼리."""
    # (platform, problem_reference) 로 묶는다 — 재제출 사이 제목/태그가 바뀌어도 한 문제다.
    partition = (Review.platform, Review.problem_reference)
    latest = func.row_number().over(partition_by=partition, order_by=Review.created_at.desc()).label("round_rank")
    total_rounds = func.count().over(partition_by=partition).label("submission_count")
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
        total_rounds,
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


def get_reviews_by_problem(platform: str, problem_reference: str) -> list:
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


def get_problems_missing_statement(platform: str | None = None) -> list:
    """problem_statement 가 빈 행이 있는 문제를 (platform, problem_reference) 단위로 모은다.

    `empty_rows` 는 채울 행 수다. 최근 회차 순을 유지한다.
    """
    with open_session() as session:
        select_statement = (
            select(Review.platform, Review.problem_reference)
            .where(Review.problem_statement == "")
            .order_by(Review.created_at.desc())
        )
        if platform:
            select_statement = select_statement.where(Review.platform == platform)
        rows = session.execute(select_statement).mappings().all()

    grouped: dict[tuple[str, str], dict] = {}
    for row in rows:
        key = (row["platform"], row["problem_reference"])
        group = grouped.setdefault(
            key,
            {
                "platform": row["platform"],
                "problem_reference": row["problem_reference"],
                "empty_rows": 0,
            },
        )
        group["empty_rows"] += 1
    return list(grouped.values())


def set_problem_statement(platform: str, problem_reference: str, statement: str) -> int:
    """해당 문제의 problem_statement 가 빈 행만 채우고 갱신 행 수를 반환한다."""
    if not statement:
        return 0
    with open_session(commit=True) as session:
        result = session.execute(
            update(Review)
            .where(
                Review.platform == platform,
                Review.problem_reference == problem_reference,
                Review.problem_statement == "",
            )
            .values(problem_statement=statement)
        )
        return result.rowcount or 0


def get_tier_history(platform: str) -> list:
    """성장 곡선용 — 난이도 있는 문제의 첫 등장 한 점씩, created_at 오름차순.

    `level` 은 백준 티어(1~30), Codeforces 레이팅, LeetCode 난이도(1~3)다.
    첫 등장을 남긴다. 마지막 회차를 남기면 재제출이 그 점을 오늘로 옮겨 지난 구간의
    곡선이 소급해서 바뀐다.
    """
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
        rows = (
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
    if platform == "codeforces":
        # 레이팅은 라벨("Codeforces 1400")에만 있다. 숫자가 아닌 라벨은 뺀다.
        ratings = [parse_codeforces_rating(row["tier_name"]) for row in rows]
        return [{**row, "level": rating} for row, rating in zip(rows, ratings, strict=True) if rating]
    return [{**row, "level": row["tier"]} for row in rows]


def parse_codeforces_rating(tier_name: str) -> int | None:
    rating = (tier_name or "").removeprefix("Codeforces ")
    return int(rating) if rating.isdigit() else None


def get_review_history(limit: int = 10, platform: str | None = None) -> list:
    with open_session() as session:
        select_statement = select(
            Review.id,
            Review.problem_id,
            Review.platform,
            Review.problem_reference,
            Review.title,
            Review.tier,
            Review.tier_name,
            Review.tags,
            Review.efficiency,
            Review.created_at,
        )
        if platform:
            select_statement = select_statement.where(Review.platform == platform.strip().lower())
        select_statement = select_statement.order_by(Review.created_at.desc()).limit(limit)
        rows = session.execute(select_statement).mappings().all()
    result = [dict(row) for row in rows]
    for row in result:
        normalize_common_row(row)
    return result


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


def get_tag_weakness_data(
    platform: str, min_tier: int | None = None, tag_key: Callable[[str], str] | None = None
) -> list:
    """추천이 쓰는 태그별 (풀이 수, 수준 근처 풀이 수, 마지막 풀이일, poor 비율).

    poor 비율은 tag_stats 를 읽지 않고 reviews 에서 직접 센다 — 그 표의 재계산은
    get_tag_statistics() 만 트리거하므로 추천 경로에서는 낡은 값이 남는다.
    모집단은 통계 화면과 같다: BOJ 는 문제당 첫 판정 행, CF 는 전 회차.
    solve_count 는 회차가 아니라 문제 수다(리뷰 + 가져온 기록 합집합).
    near_count 는 그중 tier >= min_tier 인 문제 수다 — 쉬운 문제를 많이 푼 태그가 지금 수준에서도
    강한 태그로 보이지 않게 한다. min_tier 가 없으면 solve_count 와 같다.
    tag_key 를 주면 행마다 태그 이름을 그 값으로 바꿔(한 행 안의 중복은 하나로) 센다 — 옛 이름과 새 이름을
    한 태그로 묶어도 같은 문제를 두 번 세거나 비효율 비율을 따로 내지 않는다. 결과의 tag 도 바꾼 값이다.
    """
    review_rows, solved_rows = _read_tag_rows(platform, tag_key)
    tag_data = _count_tag_solves(review_rows, solved_rows, min_tier)

    # 위에서 읽어온 행으로 센다 — 같은 테이블을 다시 스캔하지 않는다.
    counted = _pick_first_judged_rows(review_rows) if platform == "boj" else review_rows
    poor_ratio_by_tag = {
        tag: counts["poor_count"] / counts["total_count"]
        for tag, counts in _tally_tag_efficiency(counted).items()
        if counts["total_count"] > 0
    }

    return [
        {
            "tag": tag,
            "solve_count": data["count"],
            "near_count": data["near"],
            "last_solved_at": data["last_date"],
            "poor_ratio": poor_ratio_by_tag.get(tag, 0.0),
        }
        for tag, data in tag_data.items()
    ]


def _read_tag_rows(platform: str, tag_key: Callable[[str], str] | None) -> tuple[list[dict], list[dict]]:
    """(리뷰 행, 가져온 기록 행). tags 는 파싱해 두고, tag_key 가 있으면 그 값으로 바꾼다."""
    with open_session() as session:
        review_statement = (
            select(Review.problem_reference, Review.tags, Review.efficiency, Review.created_at, Review.tier)
            .where(Review.platform == platform)
            .order_by(Review.created_at.asc())
        )  # _pick_first_judged_rows 가 순서를 요구한다
        solved_statement = select(
            SolvedHistory.problem_reference, SolvedHistory.tags, SolvedHistory.imported_at, SolvedHistory.tier
        ).where(SolvedHistory.platform == platform)
        review_rows = [dict(row) for row in session.execute(review_statement).mappings().all()]
        solved_rows = [dict(row) for row in session.execute(solved_statement).mappings().all()]

    for row in review_rows + solved_rows:
        tags = json.loads(row["tags"])
        row["tags"] = list(dict.fromkeys(map(tag_key, tags))) if tag_key else tags
    return review_rows, solved_rows


def _count_tag_solves(review_rows: list[dict], solved_rows: list[dict], min_tier: int | None) -> dict:
    """태그 → {"count": 푼 문제 수, "near": 수준 근처 문제 수, "last_date": 마지막 풀이일}."""
    # solve_count 는 문제 수다 — 회차를 세면 재제출이 많은 태그일수록 덜 취약해 보인다.
    tag_data = {}
    seen_references: dict[str, set] = {}
    near_references: dict[str, set] = {}

    def _tally(tags, reference, date, tier):
        for tag in tags:
            if tag not in tag_data:
                tag_data[tag] = {"count": 0, "near": 0, "last_date": ""}
                seen_references[tag] = set()
                near_references[tag] = set()
            if reference not in seen_references[tag]:
                seen_references[tag].add(reference)
                tag_data[tag]["count"] += 1
            if (min_tier is None or tier >= min_tier) and reference not in near_references[tag]:
                near_references[tag].add(reference)
                tag_data[tag]["near"] += 1
            if date > tag_data[tag]["last_date"]:
                tag_data[tag]["last_date"] = date

    for row in review_rows:
        _tally(row["tags"], row["problem_reference"], row.get("created_at", ""), row["tier"])
    for row in solved_rows:
        _tally(row["tags"], row["problem_reference"], row.get("imported_at", ""), row["tier"])
    return tag_data
