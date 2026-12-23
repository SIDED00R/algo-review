"""리뷰한 문제의 메모·즐겨찾기와 복습 알림."""

from datetime import UTC, datetime

from fastapi import APIRouter, Query

import db
from routes.api_schemas import ProblemMarkRequest
from routes.request_validation import require_platform, require_problem_reference
from services import repeat_schedule

router = APIRouter()

# UTC-12 ~ UTC+14.
_MIN_UTC_OFFSET_MINUTES, _MAX_UTC_OFFSET_MINUTES = -12 * 60, 14 * 60


@router.post("/api/problem-marks/{platform}/{problem_reference}", response_model=None)
def save_problem_mark(platform: str, problem_reference: str, request: ProblemMarkRequest) -> dict:
    """보낸 값만 바꾼다. 저장한 뒤의 메모와 즐겨찾기 상태를 돌려준다."""
    platform = require_platform(platform)
    reference = require_problem_reference(platform, problem_reference)
    db.save_problem_mark(platform, reference, request.note, request.is_favorite)
    return db.get_problem_mark(platform, reference)


@router.get("/api/repeats", response_model=None)
def list_due_repeats(
    utc_offset_minutes: int = Query(0, ge=_MIN_UTC_OFFSET_MINUTES, le=_MAX_UTC_OFFSET_MINUTES),
) -> dict[str, list[dict]]:
    """오늘까지 다시 볼 문제. 오늘이 며칠인지는 보는 사람의 시간대라 화면이 보낸다."""
    return {"repeats": repeat_schedule.list_due_repeats(db.get_study_times(), datetime.now(UTC), utc_offset_minutes)}


@router.post("/api/repeats/{platform}/{problem_reference}", response_model=None)
def record_repeat(platform: str, problem_reference: str) -> dict[str, bool]:
    platform = require_platform(platform)
    db.add_problem_repeat(platform, require_problem_reference(platform, problem_reference))
    return {"ok": True}
