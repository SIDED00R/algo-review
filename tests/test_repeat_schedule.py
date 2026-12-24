"""복습 간격 계산(repeat_schedule) — 화면에는 결과만 나와 하루씩 어긋나도 눈에 띄지 않는다."""

from datetime import datetime

import pytest

from services import repeat_schedule


def _list_due(study_times, now, utc_offset_minutes=0):
    problem = {"problem_reference": "1000", "study_times": study_times}
    return repeat_schedule.list_due_repeats([problem], datetime.fromisoformat(now), utc_offset_minutes)


def _list_due_on(today, study_days):
    """study_days 의 UTC 자정마다 푼 문제를 today 의 UTC 자정에 조회한다."""
    return _list_due([f"{day}T00:00:00+00:00" for day in study_days], f"{today}T00:00:00+00:00")


@pytest.mark.parametrize(
    ("study_days", "due_day", "interval_days"),
    [
        (["2026-01-01"], "2026-01-02", 1),
        (["2026-01-01", "2026-01-02"], "2026-01-09", 7),
        (["2026-01-01", "2026-01-02", "2026-01-09"], "2026-02-08", 30),
        # 다시 볼 날(2026-01-09) 전에 또 풀었다.
        (["2026-01-01", "2026-01-02", "2026-01-05"], "2026-01-12", 7),
        (["2026-01-01", "2026-01-01"], "2026-01-02", 1),
    ],
)
def test_list_due_repeats_on_due_day_returns_interval_and_zero_overdue(study_days, due_day, interval_days):
    [repeat] = _list_due_on(due_day, study_days)

    assert (repeat["interval_days"], repeat["overdue_days"]) == (interval_days, 0)


def test_list_due_repeats_all_three_repeats_done_returns_empty():
    # 30일 간격을 한 번 더 세면 2026-03-10 이 다시 볼 날이다.
    assert _list_due_on("2026-03-10", ["2026-01-01", "2026-01-02", "2026-01-09", "2026-02-08"]) == []


@pytest.mark.parametrize(
    ("study_time", "now", "is_due_in_utc", "is_due_in_korea"),
    [
        # 한국에서는 1월 2일 새벽에 풀었다 — UTC 날짜로 세면 복습이 하루 일찍 뜬다.
        ("2026-01-01T16:00:00+00:00", "2026-01-02T12:00:00+00:00", True, False),
        # 한국은 이미 1월 2일이다 — 오늘을 UTC 날짜로 세면 복습이 아침 9시에야 뜬다.
        ("2026-01-01T03:00:00+00:00", "2026-01-01T16:00:00+00:00", False, True),
    ],
)
def test_list_due_repeats_study_near_midnight_counts_days_in_viewer_timezone(
    study_time, now, is_due_in_utc, is_due_in_korea
):
    assert bool(_list_due([study_time], now)) is is_due_in_utc
    assert bool(_list_due([study_time], now, utc_offset_minutes=540)) is is_due_in_korea


@pytest.mark.parametrize(("today", "is_listed"), [("2026-01-01", False), ("2026-01-02", True), ("2026-02-02", False)])
def test_list_due_repeats_today_around_due_day_listed_only_until_expiry(today, is_listed):
    assert bool(_list_due_on(today, ["2026-01-01"])) is is_listed
