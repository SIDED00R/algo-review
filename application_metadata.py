"""화면이 쓰는 선택지·등급표·난이도 범위 — 서버의 원본에서 만들어 페이지에 실어 보낸다.

화면(HTML·JS)은 이 목록을 다시 적지 않고, 서버가 검증하는 상한·범위는 검증하는 쪽의 상수를 그대로 읽는다.
"""

import json

from db import SOLVED_STATUS, UNSOLVED_STATUS
from db.paging import DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS
from definitions.difficulty_levels import (
    CODEFORCES_RANKS,
    LEETCODE_DIFFICULTY_NAMES,
    LEVEL_LIMITS,
    TIER_GROUPS,
    TIER_LABELS,
    TIER_NAMES,
    TIER_STEPS,
)
from definitions.platforms import PLATFORM_LABELS
from definitions.problem_tags import COMMON_TAGS, CORE_TAGS
from definitions.programming_languages import DEFAULT_REVIEW_LANGUAGE, REVIEW_LANGUAGES, RUN_LANGUAGES
from definitions.review_efficiency import EFFICIENCIES, PENDING_EFFICIENCY
from llm.problem_tutor import HINT_STEPS
from routes.api_schemas import (
    CODEFORCES_IMPORT_COUNTS,
    CODEFORCES_IMPORT_DEFAULT,
    LEETCODE_IMPORT_COUNTS,
    LEETCODE_IMPORT_DEFAULT,
    MAX_ANSWER_CHARACTERS,
    MAX_ASK_TURN_COUNT,
    MAX_NOTE_CHARACTERS,
)
from services.recommender import DIFFICULTY_RATINGS, DISLIKE

# 화면에 놓는 플랫폼 순서.
PLATFORM_ORDER = ("boj", "codeforces", "leetcode")
_DEFAULT_PLATFORM = "codeforces"
_DEFAULT_STATISTICS_PLATFORM = "boj"

# Codeforces 난이도 눈금 — 문제 레이팅은 100 단위다.
_CODEFORCES_RATING_STEP = 100

# 서버가 받는 정렬 키와 그 이름. 첫 항목이 기본 정렬이다(db.get_problems_grouped·db.get_solved_history).
_REVIEW_SORTS = (
    ("recent", "최근순"),
    ("oldest", "오래된순"),
    ("tier_desc", "난이도 높은순"),
    ("tier_asc", "난이도 낮은순"),
    ("problem_id_asc", "문제 번호순"),
)
_IMPORT_SORTS = (
    ("date-desc", "최근 가져온 순"),
    ("id-asc", "번호 오름차순"),
    ("id-desc", "번호 내림차순"),
    ("tier-desc", "난이도 높은 순"),
    ("tier-asc", "난이도 낮은 순"),
)

# 문제 탭의 풀이 여부 조건. 첫 항목(빈 값)은 거르지 않는다(db.problems.search_problems).
_PROBLEM_STATUSES = (
    ("", "풀이 여부 모두"),
    (UNSOLVED_STATUS, "안 푼 문제"),
    (SOLVED_STATUS, "푼 문제"),
)


def _build_boj_levels() -> tuple[list[dict], list[dict]]:
    step_count = len(TIER_STEPS)
    groups, levels = [], []
    for group_index, (key, name, label, letter) in enumerate(TIER_GROUPS):
        low = group_index * step_count + 1
        groups.append({"key": key, "name": name, "label": label, "low": low, "high": low + step_count - 1})
        for step_index in range(step_count):
            tier = low + step_index
            levels.append(
                {
                    "value": tier,
                    "name": TIER_NAMES[tier],
                    "label": TIER_LABELS[tier],
                    "short": f"{letter}{step_count - step_index}",
                    "group": key,
                }
            )
    return groups, levels


def _build_codeforces_levels() -> tuple[list[dict], list[dict]]:
    low_limit, high_limit = LEVEL_LIMITS["codeforces"]
    groups = []
    for index, (key, name, low) in enumerate(CODEFORCES_RANKS):
        high = CODEFORCES_RANKS[index + 1][2] - 1 if index + 1 < len(CODEFORCES_RANKS) else None
        groups.append({"key": key, "name": name, "label": name, "low": max(low, low_limit), "high": high})

    def find_group_key(rating):
        return next(group["key"] for group in reversed(groups) if rating >= group["low"])

    levels = [
        {
            "value": rating,
            "name": str(rating),
            "label": str(rating),
            "short": str(rating),
            "group": find_group_key(rating),
        }
        for rating in range(low_limit, high_limit + 1, _CODEFORCES_RATING_STEP)
    ]
    return groups, levels


def _build_leetcode_levels() -> tuple[list[dict], list[dict]]:
    low_limit, high_limit = LEVEL_LIMITS["leetcode"]
    groups, levels = [], []
    for tier in range(low_limit, high_limit + 1):
        name = LEETCODE_DIFFICULTY_NAMES[tier]
        groups.append({"key": name.lower(), "name": name, "label": name, "low": tier, "high": tier})
        # 약칭은 육각형 안에 들어가는 네 글자까지다.
        short = name if len(name) <= 4 else name[:3]
        levels.append({"value": tier, "name": name, "label": name, "short": short, "group": name.lower()})
    return groups, levels


def _build_platform_levels() -> tuple[dict, dict]:
    """플랫폼별 (등급 묶음, 난이도 목록)을 만든다."""
    level_groups, levels = {}, {}
    level_builders = (
        ("boj", _build_boj_levels),
        ("codeforces", _build_codeforces_levels),
        ("leetcode", _build_leetcode_levels),
    )
    for platform, build in level_builders:
        level_groups[platform], levels[platform] = build()
    return level_groups, levels


def _build_application_metadata() -> dict:
    level_groups, levels = _build_platform_levels()
    return {
        "platforms": [{"id": platform, "label": PLATFORM_LABELS[platform]} for platform in PLATFORM_ORDER],
        "default_platform": _DEFAULT_PLATFORM,
        "default_statistics_platform": _DEFAULT_STATISTICS_PLATFORM,
        "levels": levels,
        "level_groups": level_groups,
        "review_languages": [{"value": value, "label": label, "mode": mode} for value, label, mode in REVIEW_LANGUAGES],
        "default_review_language": DEFAULT_REVIEW_LANGUAGE,
        "run_languages": [
            {"value": value, "label": label, "mode": mode, "review_language": review, "sql_only": sql_only}
            for value, label, mode, review, sql_only in RUN_LANGUAGES
        ],
        "import_counts": {
            "codeforces": {"options": list(CODEFORCES_IMPORT_COUNTS), "default": CODEFORCES_IMPORT_DEFAULT},
            "leetcode": {"options": list(LEETCODE_IMPORT_COUNTS), "default": LEETCODE_IMPORT_DEFAULT},
        },
        "page_sizes": {"options": list(PAGE_SIZE_OPTIONS), "default": DEFAULT_PAGE_SIZE},
        "review_sorts": [{"value": value, "label": label} for value, label in _REVIEW_SORTS],
        "import_sorts": [{"value": value, "label": label} for value, label in _IMPORT_SORTS],
        "problem_statuses": [{"value": value, "label": label} for value, label in _PROBLEM_STATUSES],
        # 사이트를 고르지 않았을 때 문제 탭과 찾기 창이 쓰는 태그. 사이트를 고르면 recommend_tags 를 쓴다.
        "problem_tags": [{"value": key, "label": name} for key, name, _keys in COMMON_TAGS],
        "efficiencies": [{"key": key, "label": label} for key, label in EFFICIENCIES],
        "pending_efficiency": PENDING_EFFICIENCY,
        "recommend_tags": {
            platform: [{"value": search_tag, "label": name} for search_tag, name in CORE_TAGS[platform]]
            for platform in PLATFORM_ORDER
        },
        "difficulty_ratings": [{"key": key, "label": label} for key, label in DIFFICULTY_RATINGS],
        "recommend_dislike": {"key": DISLIKE[0], "label": DISLIKE[1]},
        "hint_steps": [name for name, _scope in HINT_STEPS],
        "max_note_characters": MAX_NOTE_CHARACTERS,
        "max_answer_characters": MAX_ANSWER_CHARACTERS,
        "max_ask_turn_count": MAX_ASK_TURN_COUNT,
        # 기록 탭과 가져온 문제 표의 난이도 필터가 쓰는 '난이도 없음' 그룹(백준 티어 0).
        "unrated_group": {"key": "unrated", "name": TIER_NAMES[0], "label": TIER_NAMES[0], "low": 0, "high": 0},
    }


def build_application_metadata_script_json() -> str:
    """`<script type="application/json">` 안에 넣을 JSON. `</script>` 로 문서가 끊기지 않게 `<` 를 이스케이프한다."""
    return json.dumps(_build_application_metadata(), ensure_ascii=False).replace("<", "\\u003c")
