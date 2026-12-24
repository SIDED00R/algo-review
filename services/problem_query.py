"""찾기 창과 문제 화면의 검색어 해석 — '골드 dp', 'codeforces 1400' 처럼 섞어 쓴 말을 조건과 낱말로 나눈다."""

import re
from dataclasses import dataclass

from definitions.difficulty_levels import (
    CODEFORCES_RANKS,
    LEETCODE_DIFFICULTY_NAMES,
    LEVEL_LIMITS,
    TIER_GROUPS,
    TIER_STEPS,
)

_PLATFORM_WORDS = {
    "백준": "boj",
    "boj": "boj",
    "codeforces": "codeforces",
    "cf": "codeforces",
    "코드포스": "codeforces",
    "코포": "codeforces",
    "leetcode": "leetcode",
    "lc": "leetcode",
    "리트코드": "leetcode",
    "릿코드": "leetcode",
}

_STEP_COUNT = len(TIER_STEPS)
# 백준 등급을 부르는 말 → 등급 순서. 영어 이름과 약칭은 제목에도 흔해 단계 숫자가 붙었을 때(g3, gold3)만 등급이다.
_BOJ_LABELS = {label: index for index, (_key, _name, label, _letter) in enumerate(TIER_GROUPS)} | {"다이아": 4}
_BOJ_STEPPED_NAMES = (
    _BOJ_LABELS
    | {key: index for index, (key, _name, _label, _letter) in enumerate(TIER_GROUPS)}
    | {letter.lower(): index for index, (_key, _name, _label, letter) in enumerate(TIER_GROUPS)}
)
_STEPPED_WORD = re.compile(rf"(\D+)([1-{_STEP_COUNT}])")


@dataclass(frozen=True)
class ProblemQuery:
    """검색어에서 읽은 조건. low 와 high 는 난이도 범위이고 없으면 None."""

    platform: str
    low: int | None
    high: int | None
    words: list[str]


def parse_problem_query(text: str, platform: str = "") -> ProblemQuery:
    """검색어를 사이트, 난이도 범위, 낱말로 나눈다.

    platform 은 화면에서 이미 고른 사이트다. 다른 사이트의 등급 이름은 낱말로 남는다.
    """
    tokens = text.lower().split()
    named = next((_PLATFORM_WORDS[token] for token in tokens if token in _PLATFORM_WORDS), "")
    if named and platform in ("", named):
        platform = named
        tokens = [token for token in tokens if _PLATFORM_WORDS.get(token) != named]

    words = []
    level_range = None
    for token in tokens:
        if level_range is None:
            level_range = _parse_level(token, platform)
            if level_range is not None:
                continue
        elif _is_step_after_group(token, level_range):
            # '골드 3' 처럼 띄어 쓴 단계다.
            level = level_range[1] + _STEP_COUNT - int(token)
            level_range = ("boj", level, level)
            continue
        words.append(token)
    if level_range is None:
        return ProblemQuery(platform, None, None, words)
    return ProblemQuery(*level_range, words)


def _is_step_after_group(token: str, level_range: tuple[str, int, int]) -> bool:
    platform, low, high = level_range
    return platform == "boj" and high - low == _STEP_COUNT - 1 and token in map(str, range(1, _STEP_COUNT + 1))


def _parse_level(token: str, platform: str) -> tuple[str, int, int] | None:
    """등급을 부르는 말이면 (사이트, 최소, 최대). 레이팅과 영어 난이도는 사이트를 정했을 때만 난이도로 읽는다."""
    if platform in ("", "boj"):
        return _parse_boj_level(token)
    if platform == "codeforces":
        return _parse_codeforces_level(token)
    if platform == "leetcode":
        tier = next((tier for tier, name in LEETCODE_DIFFICULTY_NAMES.items() if name.lower() == token), None)
        return ("leetcode", tier, tier) if tier else None
    return None


def _parse_boj_level(token: str) -> tuple[str, int, int] | None:
    if token in _BOJ_LABELS:
        low = _BOJ_LABELS[token] * _STEP_COUNT + 1
        return "boj", low, low + _STEP_COUNT - 1
    match = _STEPPED_WORD.fullmatch(token)
    if match is None or match[1] not in _BOJ_STEPPED_NAMES:
        return None
    level = _BOJ_STEPPED_NAMES[match[1]] * _STEP_COUNT + 1 + _STEP_COUNT - int(match[2])
    return "boj", level, level


def _parse_codeforces_level(token: str) -> tuple[str, int, int] | None:
    lowest, highest = LEVEL_LIMITS["codeforces"]
    if token.isascii() and token.isdigit() and lowest <= int(token) <= highest and int(token) % 100 == 0:
        return "codeforces", int(token), int(token)
    for index, (key, _name, low) in enumerate(CODEFORCES_RANKS):
        if key == token:
            is_last = index + 1 == len(CODEFORCES_RANKS)
            return "codeforces", max(low, lowest), highest if is_last else CODEFORCES_RANKS[index + 1][2] - 1
    return None
