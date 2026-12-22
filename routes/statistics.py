from datetime import UTC, datetime, timedelta

from fastapi import APIRouter

import db
import weakness_types
from application_metadata import PLATFORM_ORDER
from routes.average_difficulty import get_average_difficulty
from routes.request_validation import build_unsupported_platform_response, require_platform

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
        "pending_count": db.get_problems_grouped(efficiency=db.PENDING_EFFICIENCY, per_page=1)["total"],
        "activity_weeks": _ACTIVITY_WEEKS,
        # 날짜별로 묶지 않고 시각을 그대로 준다 — 날짜 경계는 보는 사람의 시간대라 화면이 정한다.
        "submission_times": db.get_submission_times(since.isoformat()),
    }


def _build_platform_overview(platform: str) -> dict:
    average_tier, graded, average_tier_name = get_average_difficulty(platform)
    return {
        "platform": platform,
        "total_reviews": db.get_total_review_count(platform),
        # 등급 있는 기록이 없으면 평균은 추천용 기본값이라 화면에 내지 않는다.
        "average_tier": average_tier if graded else 0,
        "average_tier_name": average_tier_name,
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

    history = db.get_review_history(20, platform=platform)
    total_reviews = db.get_total_review_count(platform)

    if platform == "codeforces":
        return _build_codeforces_statistics(history, total_reviews)
    if platform == "boj":
        return _build_boj_statistics(history, total_reviews)
    if platform == "leetcode":
        return _build_leetcode_statistics(history, total_reviews)
    raise build_unsupported_platform_response(platform)


def _build_codeforces_statistics(history: list[dict], total_reviews: int) -> dict:
    _, _, average_tier_name = get_average_difficulty("codeforces")
    tag_statistics = db.get_platform_tag_statistics("codeforces")
    return {
        "platform": "codeforces",
        "average_tier_name": average_tier_name,
        "total_reviews": total_reviews,
        "tag_statistics": tag_statistics,
        "history": history,
    }


def _build_boj_statistics(history: list[dict], total_reviews: int) -> dict:
    average_tier, graded, average_tier_name = get_average_difficulty("boj")
    tag_statistics = db.get_tag_statistics()
    return {
        "platform": "boj",
        # 등급 있는 기록이 없으면 average_tier 는 추천용 기본값(10.0)이다 — 그대로 내보내면
        # 기록이 없는 사용자에게 "Silver I" 가 뜬다.
        "average_tier": average_tier if graded else 0,
        "average_tier_name": average_tier_name,
        "total_reviews": total_reviews,
        "tag_statistics": tag_statistics,
        "history": history,
    }


def _build_leetcode_statistics(history: list[dict], total_reviews: int) -> dict:
    average_tier, graded, average_tier_name = get_average_difficulty("leetcode")
    return {
        "platform": "leetcode",
        "average_tier": average_tier if graded else 0,
        "average_tier_name": average_tier_name,
        "total_reviews": total_reviews,
        "tag_statistics": db.get_platform_tag_statistics("leetcode"),
        "history": history,
    }
