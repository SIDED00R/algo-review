from fastapi import APIRouter

import db
from routes.average_difficulty import get_average_difficulty
from routes.request_validation import require_platform, unsupported_platform_400

router = APIRouter()


@router.get("/api/tier-history")
def get_tier_history():
    return {"history": db.get_tier_history()}


@router.get("/api/stats")
def get_stats(platform: str | None = "boj"):
    platform = require_platform(platform)

    history = db.get_review_history(20, platform=platform)
    total_reviews = db.get_total_review_count(platform)

    if platform == "codeforces":
        return _build_codeforces_statistics(history, total_reviews)
    if platform == "boj":
        return _build_boj_statistics(history, total_reviews)
    if platform == "leetcode":
        return _build_leetcode_statistics(history, total_reviews)
    raise unsupported_platform_400(platform)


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
