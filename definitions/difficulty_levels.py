"""플랫폼별 난이도 등급 상수 — 백준 티어, Codeforces 레이팅 등급, LeetCode 난이도.

여러 층이 함께 쓰는 순수 값만 둔다.
"""

import itertools

from definitions.platforms import build_unsupported_platform_error

# 요청으로 고를 수 있는 난이도 끝값(백준 티어 1~30 / CF 레이팅 / LC Easy~Hard).
LEVEL_LIMITS = {"boj": (1, 30), "codeforces": (800, 3500), "leetcode": (1, 3)}

# LeetCode 난이도. reviews.tier 에 1~3 으로 저장하고 tier_name 은 get_leetcode_difficulty_label 을 쓴다.
LEETCODE_DIFFICULTY_NAMES = {1: "Easy", 2: "Medium", 3: "Hard"}

# 백준(solved.ac) 티어 그룹 — 그룹마다 5단계, 1(Bronze V)부터 30(Ruby I)까지.
# (key, 영문 이름, 한글 이름, 약칭 글자). key 는 화면의 배지 색 클래스(tier-<key>)이기도 하다.
TIER_GROUPS = (
    ("bronze", "Bronze", "브론즈", "B"),
    ("silver", "Silver", "실버", "S"),
    ("gold", "Gold", "골드", "G"),
    ("platinum", "Platinum", "플래티넘", "P"),
    ("diamond", "Diamond", "다이아몬드", "D"),
    ("ruby", "Ruby", "루비", "R"),
)
TIER_STEPS = ("V", "IV", "III", "II", "I")

# 저장·파싱되는 표준 이름("Gold IV"). reviews.tier_name 과 solved.ac 응답 해석이 이 표를 쓴다.
TIER_NAMES = {0: "Unrated"} | {
    tier: f"{name} {step}"
    for tier, ((_, name, _, _), step) in enumerate(itertools.product(TIER_GROUPS, TIER_STEPS), start=1)
}
# 화면에 보이는 이름("골드 IV").
TIER_LABELS = {
    tier: f"{label} {step}"
    for tier, ((_, _, label, _), step) in enumerate(itertools.product(TIER_GROUPS, TIER_STEPS), start=1)
}

# Codeforces 레이팅 등급 — (key, 이름, 하한). 상한은 다음 등급 하한 - 1. key 는 배지 색 클래스(cf-<key>)다.
CODEFORCES_RANKS = (
    ("newbie", "Newbie", 0),
    ("pupil", "Pupil", 1200),
    ("specialist", "Specialist", 1400),
    ("expert", "Expert", 1600),
    ("candidate-master", "Candidate Master", 1900),
    ("master", "Master", 2100),
    ("grandmaster", "Grandmaster", 2400),
)


def check_level_range(platform: str, low: int | None, high: int | None) -> None:
    """주어진 끝값이 플랫폼 한계 안인지, 둘 다 주어졌으면 최소 ≤ 최대인지. 아니면 ValueError(사용자 문구)."""
    if platform not in LEVEL_LIMITS:
        raise build_unsupported_platform_error(platform)
    limit_low, limit_high = LEVEL_LIMITS[platform]
    for level in (low, high):
        if level is not None and not limit_low <= level <= limit_high:
            raise ValueError(f"난이도는 {limit_low}~{limit_high} 사이여야 합니다.")
    if low is not None and high is not None and low > high:
        raise ValueError("최소 난이도가 최대 난이도보다 큽니다.")


def get_leetcode_difficulty_label(tier: int) -> str:
    """저장·파싱되는 LeetCode 난이도 표준 라벨: 'LeetCode Easy'. 범위 밖은 'LeetCode Unrated'."""
    return f"LeetCode {LEETCODE_DIFFICULTY_NAMES.get(tier, 'Unrated')}"


def get_codeforces_rating_label(rating: int | None) -> str:
    """저장·파싱되는 CF 난이도 표준 라벨: 있으면 'Codeforces {rating}', 없으면 'Codeforces Unrated'."""
    return f"Codeforces {rating}" if rating else "Codeforces Unrated"


def build_level_name(platform: str, level: int) -> str:
    """기록에 저장하는 난이도 이름(tier_name)."""
    if platform == "boj":
        return TIER_NAMES.get(level, "Unknown")
    if platform == "codeforces":
        return get_codeforces_rating_label(level)
    if platform == "leetcode":
        return get_leetcode_difficulty_label(level)
    raise build_unsupported_platform_error(platform)
