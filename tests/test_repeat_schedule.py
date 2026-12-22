"""복습 간격 계산(repeat_schedule) — 화면에는 결과만 나와 하루씩 어긋나도 눈에 띄지 않는다."""

from datetime import UTC, date, datetime

import pytest

import repeat_schedule


@pytest.mark.parametrize(
    ("study_days", "expected"),
    [
        ([1], (1, date(2026, 1, 2))),
        ([1, 2], (7, date(2026, 1, 9))),
        ([1, 2, 9], (30, date(2026, 2, 8))),
        # 다시 볼 날이 되기 전에 또 푼 것은 복습이 아니다 — 7일 간격인 채로 그날부터 다시 센다.
        ([1, 2, 5], (7, date(2026, 1, 12))),
        ([1, 1], (1, date(2026, 1, 2))),
    ],
)
def test_find_next_repeat_study_history_returns_interval_and_due_date(study_days, expected):
    assert repeat_schedule.find_next_repeat([date(2026, 1, day) for day in study_days]) == expected


def test_find_next_repeat_all_three_repeats_done_returns_none():
    studied = [date(2026, 1, 1), date(2026, 1, 2), date(2026, 1, 9), date(2026, 2, 8)]

    assert repeat_schedule.find_next_repeat(studied) is None


def _list_due(study_time, now, utc_offset_minutes=0):
    problem = {"problem_reference": "1000", "study_times": [study_time]}
    return repeat_schedule.list_due_repeats([problem], datetime.fromisoformat(now), utc_offset_minutes)


@pytest.mark.parametrize(
    ("study_time", "now", "is_due_in_utc", "is_due_in_korea"),
    [
        # 한국에서는 1월 2일 새벽에 풀었다 — UTC 날짜로 세면 복습이 하루 일찍 뜬다.
        ("2026-01-01T16:00:00+00:00", "2026-01-02T12:00:00+00:00", True, False),
        # 한국은 이미 1월 2일이다 — 오늘을 UTC 날짜로 세면 복습이 아침 9시에야 뜬다.
        ("2026-01-01T03:00:00+00:00", "2026-01-01T16:00:00+00:00", False, True),
    ],
)
def test_list_due_repeats_counts_days_in_viewer_timezone(study_time, now, is_due_in_utc, is_due_in_korea):
    assert bool(_list_due(study_time, now)) is is_due_in_utc
    assert bool(_list_due(study_time, now, utc_offset_minutes=540)) is is_due_in_korea


@pytest.mark.parametrize(("day", "is_listed"), [(1, False), (2, True), (31, False)])
def test_list_due_repeats_lists_only_from_due_day_to_expiry(day, is_listed):
    now = datetime(2026, 1 if day < 31 else 2, day if day < 31 else 2, tzinfo=UTC).isoformat()

    assert bool(_list_due("2026-01-01T00:00:00+00:00", now)) is is_listed
