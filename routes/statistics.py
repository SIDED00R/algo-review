from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter

import db
from application_metadata import PLATFORM_ORDER
from definitions import weakness_types
from definitions.review_efficiency import PENDING_EFFICIENCY
from routes.average_difficulty import get_average_difficulty
from routes.request_validation import require_platform

router = APIRouter()

# 홈의 제출 달력이 보여주는 주 수. 화면은 응답에 실린 이 값으로 칸 수를 정한다.
_ACTIVITY_WEEKS = 53


@router.get("/api/overview", response_model=None)
def get_overview() -> dict:
    """홈 탭의 현황 — 플랫폼별 문제 수와 평균 난이도, 리뷰 대기 문제 수, 최근 제출 시각."""
    # 시간대 차이로 첫 날의 제출이 잘리지 않게 하루를 더 읽는다.
    since = datetime.now(UTC) - timedelta(weeks=_ACTIVITY_WEEKS, days=1)
    return {
        "platforms": [_build_platform_overview(platform) for platform in PLATFORM_ORDER],
        "pending_count": db.get_problems_grouped(efficiency=PENDING_EFFICIENCY, per_page=1)["total"],
        "activity_weeks": _ACTIVITY_WEEKS,
        # 날짜별로 묶지 않고 시각을 그대로 준다 — 날짜 경계는 보는 사람의 시간대라 화면이 정한다.
        "submission_times": db.get_submission_times(since.isoformat()),
    }


def _build_platform_overview(platform: str) -> dict:
    _, average_name = get_average_difficulty(platform)
    return {
        "platform": platform,
        "solved_count": len(db.get_solved_references(platform)),
        "efficiency_counts": db.count_problems_by_efficiency(platform=platform),
        "average_name": average_name,
    }


@router.get("/api/tier-history", response_model=None)
def get_tier_history(platform: str = "boj") -> dict[str, list[dict]]:
    return {"history": db.get_tier_history(require_platform(platform))}


@router.get("/api/weaknesses", response_model=None)
def list_weaknesses(platform: str = "boj") -> dict[str, list[dict]]:
    """리뷰의 '개선할 점'을 유형별로 묶은 반복되는 약점."""
    return {"weaknesses": weakness_types.group_weaknesses(db.get_weaknesses(require_platform(platform)))}


@router.get("/api/stats", response_model=None)
def get_statistics(platform: str | None = "boj") -> dict:
    platform = require_platform(platform)

    solved = db.get_solved_levels(platform)
    return {
        "platform": platform,
        "solved_count": len(solved),
        # 난이도를 모르는 문제는 level 0 으로 들어 있다.
        "levels": [
            {"level": level, "count": count}
            for level, count in sorted(Counter(problem["level"] for problem in solved).items())
        ],
        # 날짜별로 묶지 않고 시각을 그대로 준다 — 월·주의 경계는 보는 사람의 시간대라 화면이 정한다.
        "solved_times": sorted(problem["solved_at"] for problem in solved if problem["solved_at"]),
        "tag_statistics": (db.get_tag_statistics() if platform == "boj" else db.get_platform_tag_statistics(platform)),
    }
