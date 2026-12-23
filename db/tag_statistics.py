"""태그별 판정 집계 — BOJ 는 증분으로 채우고 주기적으로 다시 계산하는 tag_statistics 표를, 그 밖은 리뷰를 직접 센다."""

import json
import logging
import threading
import time
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.exc import DBAPIError, IntegrityError
from sqlalchemy.orm import Session

from db.connection import open_session
from db.tables import Review, TagStatistic
from definitions.review_efficiency import PENDING_EFFICIENCY

logger = logging.getLogger("uvicorn.error")

# 전면 재계산 주기. 그 사이는 `bump_tag_statistics` 가 증분으로 메우므로 표는 최대 이만큼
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


def reset_tag_statistics_cooldown() -> None:
    """프로세스 로컬 재계산 쿨다운을 되돌린다. 테스트에서 DB 를 갈아끼울 때 쓴다."""
    _tag_statistics_state.reconciled_at = None


def bump_tag_statistics(session: Session, tags: list, efficiency: str) -> None:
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


def get_tag_statistics() -> list:
    """BOJ 태그별 good/poor 집계.

    tag_statistics 는 `bump_tag_statistics` 가 증분으로 채우는 비정규화 표다. 그 경로를 타지 않고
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


def get_platform_tag_statistics(platform: str) -> list:
    """그 플랫폼 리뷰 전 회차의 태그별 판정 집계. BOJ 는 첫 판정 행만 세는 tag_statistics
    테이블(get_tag_statistics)을 따로 쓴다."""
    with open_session() as session:
        rows = [
            dict(row)
            for row in session.execute(select(Review.tags, Review.efficiency).where(Review.platform == platform))
            .mappings()
            .all()
        ]

    counts = tally_tag_efficiency(rows)
    return sorted(counts.values(), key=lambda count: count["total_count"], reverse=True)


def pick_first_judged_rows(rows: list) -> list:
    """문제당 첫 판정 행만 남긴다. 입력은 created_at 오름차순이어야 한다.

    기준은 첫 non-pending 행 — `bump_tag_statistics` 호출부와 같다.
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


def tally_tag_efficiency(rows: list) -> dict:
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


def _reconcile_tag_statistics() -> None:
    """tag_statistics 를 reviews 에서 통째로 다시 계산해 덮어쓴다.

    tag_statistics 는 `_count_first_submission_tags(session, "boj")` 의 캐시다. 증분 갱신은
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
    return tally_tag_efficiency(pick_first_judged_rows([dict(row) for row in rows]))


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
