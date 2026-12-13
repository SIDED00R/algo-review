"""통계·추천 화면의 플랫폼별 평균 난이도 표기."""

import db
from difficulty_levels import TIER_NAMES, get_leetcode_difficulty_label
from platforms import build_unsupported_platform_error


def get_average_difficulty(platform: str) -> tuple[float, bool, str]:
    """(평균 난이도, 등급 있는 기록 존재 여부, 표시 라벨).

    두 번째 값이 False 면 평균은 추천용 기본값이라 화면에 그대로 쓰지 않는다.
    """
    if platform == "codeforces":
        average = db.get_average_codeforces_rating()
        graded = db.has_codeforces_rating()
        return average, graded, f"CF {int(average)}" if graded else "N/A"
    if platform == "boj":
        average = db.get_average_tier("boj")
        graded = db.has_graded_tier("boj")
        return average, graded, TIER_NAMES.get(int(average), "N/A") if graded else "N/A"
    if platform == "leetcode":
        graded = db.has_graded_tier("leetcode")
        # 등급 있는 기록이 없을 때의 추천 기본값은 Medium(2) — get_average_tier 의 기본값 10.0 은 BOJ 척도다.
        average = db.get_average_tier("leetcode") if graded else 2.0
        # half-up — 프런트 배지(Math.round)와 같은 규칙이다(round() 는 2.5 를 2 로 낸다).
        return average, graded, get_leetcode_difficulty_label(int(average + 0.5)) if graded else "N/A"
    raise build_unsupported_platform_error(platform)
