"""문제 목록 — DB 에 모아 둔 세 사이트의 문제를 찾고, 일주일마다 새 문제를 더한다."""

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query

import db
from definitions.difficulty_levels import check_level_range
from definitions.problem_tags import resolve_tag_keys
from routes.request_validation import require_platform
from services import problem_catalog
from services.problem_query import parse_problem_query

router = APIRouter()

_STATUSES = ("", db.SOLVED_STATUS, db.UNSOLVED_STATUS)


def _read_conditions(
    query: str = "",
    platform: str = "",
    low: int | None = Query(None, alias="min"),
    high: int | None = Query(None, alias="max"),
    tag: str = "",
    status: str = "",
) -> dict:
    """요청의 조건을 db.search_problems 의 인자로 바꾼다. 검색어 안의 난이도가 따로 고른 난이도보다 우선한다."""
    platform = require_platform(platform) if platform else ""
    if status not in _STATUSES:
        raise HTTPException(status_code=400, detail="알 수 없는 풀이 여부입니다.")
    parsed = parse_problem_query(query, platform)
    try:
        if low is not None or high is not None:
            if not platform:
                raise ValueError("난이도로 거르려면 사이트를 먼저 골라 주세요.")
            check_level_range(platform, low, high)
        tag_keys = resolve_tag_keys(parsed.platform, tag) if tag else None
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e
    has_level_word = parsed.low is not None
    return {
        "words": parsed.words,
        "platform": parsed.platform,
        "low": parsed.low if has_level_word else low,
        "high": parsed.high if has_level_word else high,
        "tag_keys": tag_keys,
        "status": status,
    }


_Conditions = Annotated[dict, Depends(_read_conditions)]


@router.get("/api/problems", response_model=None)
def search_problems(conditions: _Conditions, page: int = Query(1, ge=1), per_page: int = Query(20, ge=1)) -> dict:
    return db.search_problems(**conditions, page=page, per_page=per_page)


@router.get("/api/problems/random", response_model=None)
def pick_random_problem(conditions: _Conditions) -> dict:
    problem = db.pick_random_problem(**conditions)
    if problem is None:
        raise HTTPException(status_code=404, detail="조건에 맞는 문제가 없습니다.")
    return problem


@router.post("/api/problems/update", response_model=None)
def update_problems() -> dict[str, dict[str, int]]:
    """확인한 지 일주일이 지난 사이트만 새 문제를 읽어 온다."""
    return {"added_counts": problem_catalog.update_due_catalogs()}
