"""저장 시각을 읽어 추천 점수의 최신성(days_since)을 내는 규칙.

저장 시각은 오프셋 붙은 UTC 이고, 오프셋 없이 저장된 옛 행은 UTC 로 본다.
"""

from datetime import UTC, datetime

import pytest

import db
import recommender
from timestamps import parse_stored


@pytest.fixture
def frozen_now(monkeypatch):
    """추천기의 현재 시각을 2026-08-22 00:00 UTC 로 고정한다."""
    fixed = datetime(2026, 8, 22)

    class _Frozen(datetime):
        @classmethod
        def now(cls, tz=None):
            return fixed if tz is None else fixed.replace(tzinfo=tz)

    monkeypatch.setattr(recommender, "datetime", _Frozen)


def _import_dp_problem(imported_at):
    db.save_solved_problem(
        problem_id=1, title="t", tier=10, tags=["다이나믹 프로그래밍"], platform="boj", imported_at=imported_at
    )


def _index_by_search_tag(candidates):
    return {candidate["search_tag"]: candidate for candidate in candidates}


def test_parse_stored_bare_timestamp_returns_utc():
    """오프셋 없이 저장된 옛 행은 전부 Cloud Run(UTC)이 쓴 것이다."""
    assert parse_stored("2026-08-21T23:00:00") == datetime(2026, 8, 21, 23, tzinfo=UTC)


def test_find_weak_core_tags_offset_timestamp_gives_days_since(frozen_now):
    """naive 로 빼면 aware 값에서 TypeError 가 나 모든 태그가 365 일이 된다 — 최신성 항이 조용히 죽는다."""
    _import_dp_problem("2026-08-20T00:00:00+00:00")

    candidates = _index_by_search_tag(recommender.find_weak_core_tags("boj", 10.0))

    assert candidates["dp"]["days_since"] == 2


def test_find_weak_core_tags_future_timestamp_gives_zero_days_since(frozen_now):
    """미래 시각(시계 되돌림·수동 편집)의 음수 일수는 recency 점수의 부호를 뒤집는다."""
    _import_dp_problem("2026-08-25T00:00:00+00:00")

    candidates = _index_by_search_tag(recommender.find_weak_core_tags("boj", 10.0))

    assert candidates["dp"]["days_since"] == 0


def test_find_weak_core_tags_unparsable_timestamp_gives_365_days_since(frozen_now):
    _import_dp_problem("not-a-date")

    candidates = _index_by_search_tag(recommender.find_weak_core_tags("boj", 10.0))

    assert candidates["dp"]["days_since"] == 365
