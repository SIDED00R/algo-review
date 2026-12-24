"""홈·추천·리포트가 쓰는 플랫폼별 평균 난이도."""

import db
from definitions.difficulty_levels import LEETCODE_DIFFICULTY_NAMES, TIER_LABELS
from definitions.platforms import build_unsupported_platform_error


def get_average_difficulty(platform: str) -> tuple[float, str]:
    """플랫폼의 평균 난이도와 화면에 보일 이름을 구한다.

    Returns:
        (평균, 이름). 등급 있는 기록이 없으면 평균은 추천용 기본값이고 이름은 빈 문자열이다.
    """
    if platform == "codeforces":
        average = db.get_average_codeforces_rating()
        return average, str(int(average)) if db.has_codeforces_rating() else ""
    if platform == "boj":
        average = db.get_average_tier("boj")
        return average, TIER_LABELS[int(average)] if db.has_graded_tier("boj") else ""
    if platform == "leetcode":
        if not db.has_graded_tier("leetcode"):
            # 추천 기본값은 Medium(2) — get_average_tier 의 기본값 10.0 은 백준 척도다.
            return 2.0, ""
        average = db.get_average_tier("leetcode")
        # 반올림은 half-up 이다(round() 는 2.5 를 2 로 낸다).
        return average, LEETCODE_DIFFICULTY_NAMES[int(average + 0.5)]
    raise build_unsupported_platform_error(platform)
