import time

import db
import problem_pool
from constants import unsupported_platform

# 테마별 문제 둘러보기 — 알고리즘 분야별 대표 문제를 플랫폼별 네이티브 난이도로 제공한다.
# 테마를 여러 개 고르면 합집합을, 난이도는 고른 범위 안만 보여 준다.
# cf_tag 는 Codeforces problemset 태그명(공백 포함), boj_tag 는 solved.ac v4 태그 키, lc_tag 는 LeetCode
# topicTag slug. 키가 없는 플랫폼에는 그 테마가 없다(SQL 은 LeetCode 뿐).
# v4 는 v3 키 다수를 바꿨다(graphs→graph 등). 없는 키도 오류 없이 검색되므로 키는 /tags 목록과 대조한다.
THEMES = [
    {"id": "dp", "label": "다이나믹 프로그래밍",
     "cf_tag": "dp", "boj_tag": "dp", "lc_tag": "dynamic-programming"},
    {"id": "greedy", "label": "그리디 알고리즘",
     "cf_tag": "greedy", "boj_tag": "greedy", "lc_tag": "greedy"},
    {"id": "graphs", "label": "그래프 이론",
     "cf_tag": "graphs", "boj_tag": "graph", "lc_tag": "graph"},
    {"id": "brute-force", "label": "완전 탐색",
     "cf_tag": "brute force", "boj_tag": "brute", "lc_tag": "backtracking"},
    {"id": "dfs", "label": "DFS / 탐색",
     "cf_tag": "dfs and similar", "boj_tag": "dfs", "lc_tag": "depth-first-search"},
    {"id": "binary-search", "label": "이분 탐색",
     "cf_tag": "binary search", "boj_tag": "binary_search", "lc_tag": "binary-search"},
    {"id": "shortest-path", "label": "최단 경로",
     "cf_tag": "shortest paths", "boj_tag": "shortest_path", "lc_tag": "shortest-path"},
    {"id": "data-structures", "label": "자료 구조",
     "cf_tag": "data structures", "boj_tag": "ds", "lc_tag": "hash-table"},
    {"id": "strings", "label": "문자열",
     "cf_tag": "strings", "boj_tag": "string", "lc_tag": "string"},
    {"id": "math", "label": "수학",
     "cf_tag": "math", "boj_tag": "math", "lc_tag": "math"},
    {"id": "sql", "label": "SQL (Database)", "lc_tag": "database"},
]

_TAG_FIELD = {"boj": "boj_tag", "codeforces": "cf_tag", "leetcode": "lc_tag"}

# 고를 수 있는 난이도 끝값(백준 티어 1~30 / CF 레이팅 / LC Easy~Hard)과, 범위를 안 보낸 요청의 기본값.
# DEFAULT_RANGE 는 static/js/utils.js 플랫폼 표의 defaultRange 와 같아야 한다.
LEVEL_LIMITS = {"boj": (1, 30), "codeforces": (800, 3500), "leetcode": (1, 3)}
DEFAULT_RANGE = {"boj": (3, 20), "codeforces": (800, 2400), "leetcode": (1, 3)}

# 응답 상한 — 같은 난이도에서 테마마다 PER_THEME_CAP 개, 테마를 합친 뒤 PER_LEVEL_CAP 개.
# LeetCode 는 난이도가 셋뿐이라 크게 둔다(테마 하나에 난이도마다 8개).
PER_THEME_CAP = {"boj": 2, "codeforces": 2, "leetcode": 8}
PER_LEVEL_CAP = {"boj": 4, "codeforces": 4, "leetcode": 16}


def theme_supports(platform: str, theme: dict) -> bool:
    if platform not in _TAG_FIELD:
        raise unsupported_platform(platform)
    return _TAG_FIELD[platform] in theme


def theme_tag(platform: str, theme: dict) -> str:
    if not theme_supports(platform, theme):
        raise ValueError(f"{platform} 에는 {theme['id']} 테마가 없습니다.")
    return theme[_TAG_FIELD[platform]]


def get_theme_list(platform: str) -> list[dict]:
    return [{"id": t["id"], "label": t["label"]} for t in THEMES if theme_supports(platform, t)]


def find_theme(theme_id: str) -> dict | None:
    return next((t for t in THEMES if t["id"] == theme_id), None)


def resolve_range(platform: str, lo: int | None, hi: int | None) -> tuple[int, int]:
    """빈 끝은 기본값으로 채운다. 플랫폼 한계를 벗어나거나 최소가 최대보다 크면 ValueError."""
    if platform not in LEVEL_LIMITS:
        raise unsupported_platform(platform)
    default_lo, default_hi = DEFAULT_RANGE[platform]
    lo = default_lo if lo is None else lo
    hi = default_hi if hi is None else hi
    limit_lo, limit_hi = LEVEL_LIMITS[platform]
    if not (limit_lo <= lo <= limit_hi and limit_lo <= hi <= limit_hi):
        raise ValueError(f"난이도는 {limit_lo}~{limit_hi} 사이여야 합니다.")
    if lo > hi:
        raise ValueError("최소 난이도가 최대 난이도보다 큽니다.")
    return lo, hi


# 이미 푼 문제 집합의 짧은 메모.
# TTL(_SOLVED_TTL_SEC) 안에서는 방금 리뷰한 문제가 테마 목록에 남을 수 있다.
_SOLVED_TTL_SEC = 30
_solved_cache: dict[str, tuple[set, float]] = {}


def _solved_set(platform: str) -> set:
    hit = _solved_cache.get(platform)
    now = time.monotonic()
    if hit is not None and now - hit[1] < _SOLVED_TTL_SEC:
        return hit[0]
    if platform == "boj":
        fresh = db.get_solved_problem_ids()
    elif platform in ("codeforces", "leetcode"):
        fresh = db.get_solved_refs(platform)
    else:
        raise unsupported_platform(platform)
    _solved_cache[platform] = (fresh, now)
    return fresh


def merge_theme_problems(platform: str, pools: list[tuple[str, list[dict]]], solved: set) -> list[dict]:
    """테마별 풀(테마 id, 문제 목록)을 합친다. 푼 문제를 빼고 같은 난이도에서 테마마다 PER_THEME_CAP 개,
    합친 뒤 PER_LEVEL_CAP 개를 난이도 오름차순으로 담는다. 같은 난이도 안에서는 테마를 번갈아 담아
    앞 테마가 자리를 다 차지하지 않게 한다. 두 테마에 걸친 문제는 한 번만 담고 themes 에 둘 다 적는다."""
    diff_field = problem_pool.DIFF_FIELD[platform]
    entries: dict = {}
    for theme_index, (theme_id, pool) in enumerate(pools):
        unsolved = [p for p in pool if p["id"] not in solved]
        rank_by_level: dict = {}
        for p in problem_pool.cap_per_difficulty(unsolved, diff_field, PER_THEME_CAP[platform]):
            level = p[diff_field]
            rank = rank_by_level.get(level, 0)
            rank_by_level[level] = rank + 1
            if p["id"] in entries:
                entries[p["id"]][1]["themes"].append(theme_id)
                continue
            entries[p["id"]] = ((level, rank, theme_index), {**p, "themes": [theme_id]})
    ordered = [problem for _, problem in sorted(entries.values(), key=lambda entry: entry[0])]
    return problem_pool.cap_per_difficulty(ordered, diff_field, PER_LEVEL_CAP[platform])


def build_theme_response(platform: str, selected: list[dict], lo: int, hi: int) -> dict:
    """고른 테마들의 [lo, hi] 난이도 문제를 합친 응답. 모든 테마의 풀을 못 가져왔으면 error 를 싣는다."""
    resp = {
        "platform": platform,
        "themes": [{"id": t["id"], "label": t["label"]} for t in selected],
        "range": {"min": lo, "max": hi},
    }
    pools = []
    for theme in selected:
        pool = problem_pool.get_pool(platform, theme_tag(platform, theme), lo, hi)
        if pool is not None:
            pools.append((theme["id"], pool))
    if not pools:
        resp["problems"] = []
        resp["error"] = "문제 목록을 불러오지 못했습니다. 잠시 후 다시 시도해주세요."
        return resp
    resp["problems"] = merge_theme_problems(platform, pools, _solved_set(platform))
    return resp
