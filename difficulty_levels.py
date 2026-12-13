"""플랫폼별 난이도 등급 상수 — 백준 티어, Codeforces 레이팅 등급, LeetCode 난이도.

레이어 어디서나 참조하는 순수 값만 둔다(platforms.py 와 같은 이유).
"""

# LeetCode 난이도. reviews.tier 에 1~3 으로 저장하고 tier_name 은 아래 라벨을 쓴다.
LEETCODE_DIFFICULTY_NAMES = {1: "Easy", 2: "Medium", 3: "Hard"}


def get_leetcode_difficulty_label(tier: int) -> str:
    """저장·파싱되는 LeetCode 난이도 표준 라벨: 'LeetCode Easy'. 범위 밖은 'LeetCode Unrated'."""
    return f"LeetCode {LEETCODE_DIFFICULTY_NAMES.get(tier, 'Unrated')}"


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
    group_index * len(TIER_STEPS) + step_index + 1: f"{name} {step}"
    for group_index, (_, name, _, _) in enumerate(TIER_GROUPS)
    for step_index, step in enumerate(TIER_STEPS)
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
