"""화면이 쓰는 선택지·등급표·난이도 범위 — 서버의 원본에서 만들어 페이지에 실어 보낸다.

화면(HTML·JS)은 이 목록을 다시 적지 않는다. 두 벌로 두면 서버의 범위·이름·상한을 바꿀 때
화면만 옛 값으로 남는다. 서버가 검증하는 값(가져오기 개수 상한·페이지 크기·난이도 범위)은
검증하는 쪽의 상수를 그대로 읽는다.
"""

import json

import problem_pool
import recommender
import themes
from db import PENDING_EFFICIENCY
from db.paging import DEFAULT_PAGE_SIZE, PAGE_SIZE_OPTIONS
from difficulty_levels import CODEFORCES_RANKS, LEETCODE_DIFFICULTY_NAMES, TIER_GROUPS, TIER_NAMES, TIER_STEPS
from platforms import PLATFORM_LABELS
from problem_tutor import HINT_STEPS
from programming_languages import DEFAULT_REVIEW_LANGUAGE, REVIEW_LANGUAGES, RUN_LANGUAGES
from review_efficiency import EFFICIENCY_LABELS
from routes.api_schemas import (
    CODEFORCES_IMPORT_COUNTS,
    CODEFORCES_IMPORT_DEFAULT,
    LEETCODE_IMPORT_COUNTS,
    LEETCODE_IMPORT_DEFAULT,
    MAX_NOTE_LENGTH,
)

# 화면에 놓는 플랫폼 순서.
PLATFORM_ORDER = ("boj", "codeforces", "leetcode")
DEFAULT_PLATFORM = "codeforces"
DEFAULT_STATISTICS_PLATFORM = "boj"

# Codeforces 난이도 눈금 — 문제 레이팅은 100 단위다.
CODEFORCES_RATING_STEP = 100

# 서버가 받는 정렬 키와 그 이름. 첫 항목이 기본 정렬이다(db.reviews.get_problems_grouped·db.solved.get_solved_history).
REVIEW_SORTS = (
    ("recent", "최근순"),
    ("oldest", "오래된순"),
    ("tier_desc", "난이도 높은순"),
    ("tier_asc", "난이도 낮은순"),
    ("pid_asc", "문제 번호순"),
)
IMPORT_SORTS = (
    ("date-desc", "최근 가져온 순"),
    ("id-asc", "번호 오름차순"),
    ("id-desc", "번호 내림차순"),
    ("tier-desc", "난이도 높은 순"),
    ("tier-asc", "난이도 낮은 순"),
)

# 효율 판정(analyzer.py 가 고르는 good/ok/poor + 리뷰 없이 등록한 행) — (키, 이름, 표시 기호).
# 이름은 README 와 같은 표(EFFICIENCY_LABELS)에서 읽고, 화면 전용인 기호와 대기 행만 여기서 붙인다.
_EFFICIENCY_MARKS = {"good": "●", "ok": "◐", "poor": "●"}
EFFICIENCIES = tuple((key, label, _EFFICIENCY_MARKS[key]) for key, label in EFFICIENCY_LABELS.items()) + (
    (PENDING_EFFICIENCY, "리뷰 대기", "◌"),
)


# 난이도 배지 폭(tokens.css --w-badge-*)과 그 폭에 들어가는 약칭 글자 수. 플랫폼은 가장 긴 약칭이 들어가는
# 첫 폭을 쓴다 — 한 플랫폼의 배지는 폭이 하나라 목록의 제목 시작이 맞는다.
_BADGE_SIZES = (("short", 2), ("medium", 4), ("long", 6))


def _pick_badge_size(levels: list[dict]) -> str:
    longest = max(len(level["short"]) for level in levels)
    return next((name for name, capacity in _BADGE_SIZES if longest <= capacity), _BADGE_SIZES[-1][0])


def _build_boj_levels() -> tuple[list[dict], list[dict]]:
    steps = len(TIER_STEPS)
    groups, levels = [], []
    for group_index, (key, name, label, letter) in enumerate(TIER_GROUPS):
        low = group_index * steps + 1
        groups.append({"key": key, "name": name, "label": label, "low": low, "high": low + steps - 1})
        for step_index, step in enumerate(TIER_STEPS):
            tier = low + step_index
            levels.append(
                {
                    "value": tier,
                    "name": TIER_NAMES[tier],
                    "label": f"{label} {step}",
                    "short": f"{letter}{steps - step_index}",
                    "group": key,
                }
            )
    return groups, levels


def _build_codeforces_levels() -> tuple[list[dict], list[dict]]:
    low_limit, high_limit = problem_pool.LEVEL_LIMITS["codeforces"]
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
        for rating in range(low_limit, high_limit + 1, CODEFORCES_RATING_STEP)
    ]
    return groups, levels


def _build_leetcode_levels() -> tuple[list[dict], list[dict]]:
    low_limit, high_limit = problem_pool.LEVEL_LIMITS["leetcode"]
    groups, levels = [], []
    for tier in range(low_limit, high_limit + 1):
        name = LEETCODE_DIFFICULTY_NAMES[tier]
        groups.append({"key": name.lower(), "name": name, "label": name, "low": tier, "high": tier})
        levels.append({"value": tier, "name": name, "label": name, "short": name, "group": name.lower()})
    return groups, levels


def build_application_metadata() -> dict:
    levels, level_groups = {}, {}
    level_builders = (
        ("boj", _build_boj_levels),
        ("codeforces", _build_codeforces_levels),
        ("leetcode", _build_leetcode_levels),
    )
    for platform, build in level_builders:
        level_groups[platform], levels[platform] = build()
    return {
        "platforms": [{"id": platform, "label": PLATFORM_LABELS[platform]} for platform in PLATFORM_ORDER],
        "default_platform": DEFAULT_PLATFORM,
        "default_statistics_platform": DEFAULT_STATISTICS_PLATFORM,
        "levels": levels,
        "level_groups": level_groups,
        "badge_sizes": {platform: _pick_badge_size(levels[platform]) for platform in PLATFORM_ORDER},
        "default_range": {platform: list(bounds) for platform, bounds in themes.DEFAULT_RANGE.items()},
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
        "review_sorts": [{"value": value, "label": label} for value, label in REVIEW_SORTS],
        "import_sorts": [{"value": value, "label": label} for value, label in IMPORT_SORTS],
        "efficiencies": [{"key": key, "label": label, "mark": mark} for key, label, mark in EFFICIENCIES],
        "pending_efficiency": PENDING_EFFICIENCY,
        "recommend_tags": {
            platform: [{"value": search_tag, "label": name} for search_tag, name in recommender.CORE_TAGS[platform]]
            for platform in PLATFORM_ORDER
        },
        "recommend_feedbacks": [{"key": key, "label": label} for key, label in recommender.FEEDBACKS],
        "hint_steps": [name for name, _scope in HINT_STEPS],
        "max_note_length": MAX_NOTE_LENGTH,
        # 기록 탭 난이도 필터의 '난이도 없음' 그룹(백준 티어 0).
        "unrated_group": {"key": "unrated", "name": TIER_NAMES[0], "label": TIER_NAMES[0], "low": 0, "high": 0},
    }


def build_application_metadata_script_json() -> str:
    """`<script type="application/json">` 안에 넣을 JSON. `</script>` 로 문서가 끊기지 않게 `<` 를 이스케이프한다."""
    return json.dumps(build_application_metadata(), ensure_ascii=False).replace("<", "\\u003c")
