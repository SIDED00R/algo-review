from fastapi import APIRouter, Query

import db
from routes.request_validation import require_platform

router = APIRouter()


@router.get("/api/reviews/grouped", response_model=None)
def list_reviews_grouped(
    query: str = Query(""),
    platform: str = Query(""),
    # 난이도 그룹(bronze/silver/…)의 경계는 프론트가 풀어서 보낸다 — 서버가 같은 표를
    # 또 가지면 두 벌이 갈린다. 그룹은 BOJ 티어 체계라 호출부가 platform=boj 도 함께 준다.
    tier_min: int | None = Query(None),
    tier_max: int | None = Query(None),
    efficiency: str = Query(""),
    tag: str = Query(""),
    favorites_only: bool = Query(False),
    sort: str = Query("recent"),
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1),
) -> dict:
    found = db.get_problems_grouped(
        query=query,
        platform=platform,
        tier_min=tier_min,
        tier_max=tier_max,
        efficiency=efficiency,
        tag=tag,
        favorites_only=favorites_only,
        sort=sort,
        page=page,
        per_page=per_page,
    )
    # 판정 탭의 개수 — 판정과 즐겨찾기를 뺀 나머지 조건으로 센다.
    found["counts"] = db.count_problems_by_efficiency(
        query=query, platform=platform, tier_min=tier_min, tier_max=tier_max, tag=tag
    )
    return found


@router.get("/api/reviews/problem/{platform}/{problem_reference}", response_model=None)
def get_reviews_by_problem(platform: str, problem_reference: str) -> dict:
    platform = require_platform(platform)
    return {
        "reviews": db.get_reviews_by_problem(platform, problem_reference),
        "mark": db.get_problem_mark(platform, problem_reference),
    }
