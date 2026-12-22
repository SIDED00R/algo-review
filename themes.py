import time

import db
import problem_pool
from platforms import build_unsupported_platform_error

# 테마별 문제 둘러보기 — 알고리즘 분야별 대표 문제를 플랫폼별 네이티브 난이도로 제공한다.
# 테마를 여러 개 고르면 합집합을, 난이도는 고른 범위 안만 보여 준다.
# codeforces_tag 는 Codeforces problemset 태그명(공백 포함), boj_tag 는 solved.ac v4 태그 키, leetcode_tag 는
# LeetCode topicTag slug. 키가 없는 플랫폼에는 그 테마가 없다(SQL 은 LeetCode 뿐).
# v4 는 v3 키 다수를 바꿨다(graphs→graph 등). 없는 키도 오류 없이 검색되므로 키는 /tags 목록과 대조한다.
THEMES = [
    {
        "id": "dp",
        "label": "다이나믹 프로그래밍",
        "codeforces_tag": "dp",
        "boj_tag": "dp",
        "leetcode_tag": "dynamic-programming",
    },
    {
        "id": "greedy",
        "label": "그리디 알고리즘",
        "codeforces_tag": "greedy",
        "boj_tag": "greedy",
        "leetcode_tag": "greedy",
    },
    {"id": "graphs", "label": "그래프 이론", "codeforces_tag": "graphs", "boj_tag": "graph", "leetcode_tag": "graph"},
    {
        "id": "brute-force",
        "label": "완전 탐색",
        "codeforces_tag": "brute force",
        "boj_tag": "brute",
        "leetcode_tag": "backtracking",
    },
    {
        "id": "dfs",
        "label": "DFS / 탐색",
        "codeforces_tag": "dfs and similar",
        "boj_tag": "dfs",
        "leetcode_tag": "depth-first-search",
    },
    {
        "id": "binary-search",
        "label": "이분 탐색",
        "codeforces_tag": "binary search",
        "boj_tag": "binary_search",
        "leetcode_tag": "binary-search",
    },
    {
        "id": "shortest-path",
        "label": "최단 경로",
        "codeforces_tag": "shortest paths",
        "boj_tag": "shortest_path",
        "leetcode_tag": "shortest-path",
    },
    {
        "id": "data-structures",
        "label": "자료 구조",
        "codeforces_tag": "data structures",
        "boj_tag": "ds",
        "leetcode_tag": "hash-table",
    },
    {"id": "strings", "label": "문자열", "codeforces_tag": "strings", "boj_tag": "string", "leetcode_tag": "string"},
    {"id": "math", "label": "수학", "codeforces_tag": "math", "boj_tag": "math", "leetcode_tag": "math"},
    {"id": "sql", "label": "SQL (Database)", "leetcode_tag": "database"},
]

_TAG_FIELD = {"boj": "boj_tag", "codeforces": "codeforces_tag", "leetcode": "leetcode_tag"}

# 범위를 안 보낸 요청의 기본값(고를 수 있는 끝값은 problem_pool.LEVEL_LIMITS).
# 화면의 기본 범위도 이 값이다(application_metadata 가 페이지에 실어 보낸다).
DEFAULT_RANGE = {"boj": (3, 20), "codeforces": (800, 2400), "leetcode": (1, 3)}

# 응답 상한 — 같은 난이도에서 테마마다 새 문제 PER_THEME_CAP 개, 테마를 합친 뒤 PER_LEVEL_CAP 개.
# LeetCode 는 난이도가 셋뿐이라 크게 둔다(테마 하나에 난이도마다 8개).
PER_THEME_CAP = {"boj": 2, "codeforces": 2, "leetcode": 8}
PER_LEVEL_CAP = {"boj": 4, "codeforces": 4, "leetcode": 16}


def is_theme_supported(platform: str, theme: dict) -> bool:
    if platform not in _TAG_FIELD:
        raise build_unsupported_platform_error(platform)
    return _TAG_FIELD[platform] in theme


def get_theme_tag(platform: str, theme: dict) -> str:
    if not is_theme_supported(platform, theme):
        raise ValueError(f"{platform} 에는 {theme['id']} 테마가 없습니다.")
    return theme[_TAG_FIELD[platform]]


def list_themes(platform: str) -> list[dict]:
    return [{"id": theme["id"], "label": theme["label"]} for theme in THEMES if is_theme_supported(platform, theme)]


def find_theme(theme_id: str) -> dict | None:
    return next((theme for theme in THEMES if theme["id"] == theme_id), None)


def resolve_range(platform: str, low: int | None, high: int | None) -> tuple[int, int]:
    """빈 끝은 기본값으로 채운다. 플랫폼 한계를 벗어나거나 최소가 최대보다 크면 ValueError."""
    if platform not in DEFAULT_RANGE:
        raise build_unsupported_platform_error(platform)
    default_low, default_high = DEFAULT_RANGE[platform]
    low = default_low if low is None else low
    high = default_high if high is None else high
    problem_pool.check_level_range(platform, low, high)
    return low, high


# 이미 푼 문제 집합의 짧은 메모.
# TTL(_SOLVED_TTL_SECONDS) 안에서는 방금 리뷰한 문제가 테마 목록에 남을 수 있다.
_SOLVED_TTL_SECONDS = 30
_solved_cache: dict[str, tuple[set, float]] = {}


def _get_solved_problems(platform: str) -> set:
    cached = _solved_cache.get(platform)
    now = time.monotonic()
    if cached is not None and now - cached[1] < _SOLVED_TTL_SECONDS:
        return cached[0]
    if platform == "boj":
        fresh = db.get_solved_problem_ids()
    elif platform in ("codeforces", "leetcode"):
        fresh = db.get_solved_references(platform)
    else:
        raise build_unsupported_platform_error(platform)
    _solved_cache[platform] = (fresh, now)
    return fresh


def merge_theme_problems(platform: str, pools: list[tuple[str, list[dict]]], solved: set) -> list[dict]:
    """테마별 풀(테마 id, 문제 목록)을 합친다. 푼 문제를 빼고 난이도 오름차순으로, 같은 난이도에서는
    테마를 돌아가며 '아직 안 담긴 다음 문제'를 하나씩 담는다 — 테마마다 PER_THEME_CAP 바퀴, 합쳐서
    PER_LEVEL_CAP 개까지. 다른 테마가 먼저 담은 문제는 그 테마의 몫으로 세지 않는다.
    난이도마다 첫 테마를 한 칸씩 돌린다 — 상한에 걸려 자리를 덜 받는 테마(테마가 PER_LEVEL_CAP 보다
    많으면 아예 빠지는 테마)가 난이도마다 바뀐다.
    두 테마 이상에 걸친 문제는 한 번만 담고, 자르기 전 풀 기준으로 소속 테마를 모두 themes 에 적는다."""
    difficulty_field = problem_pool.DIFFICULTY_FIELD[platform]
    by_level_per_theme = []
    for _, pool in pools:
        by_level: dict = {}
        seen = set()  # 인접 그룹 캐시가 경계를 넘은 같은 문제를 둘 다 담고 있을 수 있다
        for problem in pool:
            if problem["id"] in solved or problem["id"] in seen:
                continue
            seen.add(problem["id"])
            by_level.setdefault(problem[difficulty_field], []).append(problem)
        by_level_per_theme.append(by_level)

    theme_count = len(pools)
    picked: dict = {}
    merged = []
    levels = sorted(set().union(*by_level_per_theme))
    for level_index, level in enumerate(levels):
        order = [(offset + level_index) % theme_count for offset in range(theme_count)]
        cursors = [0] * theme_count
        level_count = 0
        for _ in range(PER_THEME_CAP[platform]):
            for theme_index in order:
                if level_count >= PER_LEVEL_CAP[platform]:
                    break
                candidates = by_level_per_theme[theme_index].get(level, [])
                while cursors[theme_index] < len(candidates) and candidates[cursors[theme_index]]["id"] in picked:
                    cursors[theme_index] += 1
                if cursors[theme_index] < len(candidates):
                    problem = candidates[cursors[theme_index]]
                    cursors[theme_index] += 1
                    picked[problem["id"]] = {**problem, "themes": []}
                    merged.append(picked[problem["id"]])
                    level_count += 1

    for theme_id, pool in pools:
        for problem in pool:
            entry = picked.get(problem["id"])
            if entry is not None and theme_id not in entry["themes"]:
                entry["themes"].append(theme_id)
    return merged


def build_theme_response(platform: str, selected: list[dict], low: int, high: int) -> dict:
    """고른 테마들의 [low, high] 난이도 문제를 합친 응답. 모든 테마의 풀을 못 가져왔으면 error 를 싣는다.

    테마마다 진행률(범위 안 대표 문제 total 개 중 푼 solved 개)을 함께 준다. 풀을 못 가져온 테마는 둘 다 0 이다.
    """
    solved = _get_solved_problems(platform)
    pools, progress = [], []
    for theme in selected:
        pool = problem_pool.get_pool(platform, get_theme_tag(platform, theme), low, high)
        if pool is not None:
            pools.append((theme["id"], pool))
        references = {problem["id"] for problem in pool or []}
        progress.append(
            {
                "id": theme["id"],
                "label": theme["label"],
                "solved": len(references & solved),
                "total": len(references),
            }
        )
    response = {"platform": platform, "themes": progress, "range": {"min": low, "max": high}}
    if not pools:
        response["problems"] = []
        response["error"] = "문제 목록을 불러오지 못했습니다. 잠시 후 다시 시도해주세요."
        return response
    response["problems"] = merge_theme_problems(platform, pools, solved)
    return response
