"""복습할 문제 — 리뷰에 내고 1일, 그 복습에서 7일, 다시 30일 뒤에 다시 볼 문제를 고른다."""

from datetime import date, datetime, timedelta, timezone

from timestamps import parse_stored

_REPEAT_DAYS = (1, 7, 30)
# 다시 볼 날에서 이만큼 지난 문제는 알리지 않는다 — 빼지 않으면 예전에 푼 문제 전부가 한꺼번에 밀려 나온다.
_EXPIRE_DAYS = 30


def _find_next_repeat(study_dates: list[date]) -> tuple[int, date] | None:
    """이번 간격 일수와 다시 볼 날을 정한다. 세 번을 다 복습했으면 None.

    다시 볼 날이 되기 전에 또 푼 것은 복습으로 치지 않고, 간격만 그날부터 다시 센다.
    """
    step, last = 0, study_dates[0]
    for studied in study_dates[1:]:
        if step < len(_REPEAT_DAYS) and studied >= last + timedelta(days=_REPEAT_DAYS[step]):
            step += 1
        last = studied
    if step == len(_REPEAT_DAYS):
        return None
    return _REPEAT_DAYS[step], last + timedelta(days=_REPEAT_DAYS[step])


def list_due_repeats(problems: list[dict], now: datetime, utc_offset_minutes: int) -> list[dict]:
    """오늘까지 다시 볼 문제를 오래 밀린 것부터 준다. problems 는 db.get_study_times 의 결과다.

    날짜는 보는 사람의 시간대로 센다. 항목에는 study_times 대신 interval_days(이번 간격)와
    overdue_days(다시 볼 날에서 지난 날수)를 싣는다.
    """
    viewer_timezone = timezone(timedelta(minutes=utc_offset_minutes))
    today = now.astimezone(viewer_timezone).date()
    due = []
    for problem in problems:
        study_dates = [parse_stored(moment).astimezone(viewer_timezone).date() for moment in problem["study_times"]]
        next_repeat = _find_next_repeat(study_dates)
        if next_repeat is None:
            continue
        interval_days, due_date = next_repeat
        overdue_days = (today - due_date).days
        if 0 <= overdue_days <= _EXPIRE_DAYS:
            item = {key: value for key, value in problem.items() if key != "study_times"}
            due.append({**item, "interval_days": interval_days, "overdue_days": overdue_days})
    return sorted(due, key=lambda item: item["overdue_days"], reverse=True)
