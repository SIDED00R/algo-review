import time

import db
from clients import (ProblemSearchError, search_cf_problems_by_tag, search_lc_problems_by_tag,
                     search_problems_by_tag)
from constants import unsupported_platform

# 테마별 문제 둘러보기 — 알고리즘 분야별 대표 문제를 플랫폼별 네이티브 난이도로 제공한다.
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


PER_BAND = 8               # 응답에 담는 밴드당 문제 수 (테마당 최대 24개)
PER_DIFFICULTY = 2         # 응답에 담는 같은 난이도(CF rating / BOJ tier) 문제 수 상한
POOL_PER_DIFFICULTY = 20   # 캐시하는 같은 난이도 풀 크기 — 푼 문제 제외 후에도 PER_DIFFICULTY를 채울 여유분
CACHE_TTL_SEC = 24 * 3600  # 대표 문제 목록은 하루면 충분

# 난이도 밴드 (쉬움/보통/어려움) — 밴드별 최다 풀이 순 상위를 뽑는다.
BOJ_BANDS = [(3, 8), (9, 13), (14, 18)]           # B3~S3 / S2~G3 / G2~P3
CF_BANDS = [(800, 1199), (1200, 1699), (1700, 2400)]
LC_BANDS = [(1, 1), (2, 2), (3, 3)]               # Easy / Medium / Hard

# 같은 난이도 상한. LeetCode 는 밴드 하나가 난이도 하나라 밴드 크기(PER_BAND)가 곧 상한이다.
PER_DIFFICULTY_BY_PLATFORM = {"boj": PER_DIFFICULTY, "codeforces": PER_DIFFICULTY, "leetcode": PER_BAND}


def theme_supports(platform: str, theme: dict) -> bool:
    if platform not in _TAG_FIELD:
        raise unsupported_platform(platform)
    return _TAG_FIELD[platform] in theme


def get_theme_list(platform: str) -> list[dict]:
    return [{"id": t["id"], "label": t["label"]} for t in THEMES if theme_supports(platform, t)]


def find_theme(theme_id: str) -> dict | None:
    return next((t for t in THEMES if t["id"] == theme_id), None)


def _cap_per_difficulty(problems: list[dict], diff_field: str, cap: int) -> list[dict]:
    """입력 순서를 유지하며 같은 난이도 값은 앞에서부터 cap개까지만 남긴다."""
    counts: dict = {}
    kept = []
    for p in problems:
        d = p[diff_field]
        if counts.get(d, 0) < cap:
            counts[d] = counts.get(d, 0) + 1
            kept.append(p)
    return kept


def _fetch_boj_pool(boj_tag: str) -> list[list[dict]]:
    """밴드당 solved.ac 검색 1회(최다 풀이순) — 난이도별 상위 POOL_PER_DIFFICULTY개씩."""
    bands = []
    for lo, hi in BOJ_BANDS:
        # 실패한 밴드는 빈 밴드로 둔다 — 아래 get_theme_problem_pool 이 만료 캐시로
        # 채우고, 전면 실패(모든 밴드가 빔)는 error 필드로 사용자에게 알린다.
        try:
            found = search_problems_by_tag(boj_tag, lo, hi, exclude_ids=set())
        except ProblemSearchError:
            found = []
        bands.append(_cap_per_difficulty(found, "tier", POOL_PER_DIFFICULTY))
    return bands


def _fetch_cf_pool(cf_tag: str) -> list[list[dict]]:
    """CF 스냅샷 검색 1회(최다 풀이순) 후 레이팅 밴드로 버킷팅."""
    try:
        pool = search_cf_problems_by_tag(
            cf_tag, CF_BANDS[0][0], CF_BANDS[-1][1], exclude_refs=set(),
        )
    except ProblemSearchError:
        return [[] for _ in CF_BANDS]
    bands = []
    for lo, hi in CF_BANDS:
        in_band = [
            {"id": p["id"], "title": p["title"], "rating": p["rating"]}
            for p in pool
            if lo <= p["rating"] <= hi
        ]
        bands.append(_cap_per_difficulty(in_band, "rating", POOL_PER_DIFFICULTY))
    return bands


def _fetch_lc_pool(lc_tag: str) -> list[list[dict]]:
    """LC 스냅샷 검색 1회(풀이 수순) 후 난이도(Easy/Medium/Hard)로 버킷팅."""
    try:
        pool = search_lc_problems_by_tag(lc_tag, LC_BANDS[0][0], LC_BANDS[-1][1], set())
    except ProblemSearchError:
        return [[] for _ in LC_BANDS]
    bands = []
    for lo, hi in LC_BANDS:
        in_band = [p for p in pool if lo <= p["tier"] <= hi]
        bands.append(_cap_per_difficulty(in_band, "tier", POOL_PER_DIFFICULTY))
    return bands


def _pool_cache_key(platform: str, theme: dict) -> str:
    return f"themes:v2:{platform}:{theme['id']}"


def theme_pool_is_fresh(platform: str, theme: dict) -> bool:
    """캐시가 신선해 get_theme_problem_pool 이 외부 호출 없이 통과하는지."""
    return db.cache_get(_pool_cache_key(platform, theme), CACHE_TTL_SEC) is not None


def get_theme_problem_pool(platform: str, theme: dict) -> list[list[dict]] | None:
    """플랫폼·테마별 문제 풀(밴드 리스트). DB 캐시 우선, 외부 API 실패 시 만료 캐시 폴백.
    풀은 푼 문제 제외 '전' 원본이라 사용자 상태와 무관하게 캐시가 안정적이다."""
    key = _pool_cache_key(platform, theme)
    cached = db.cache_get(key, CACHE_TTL_SEC)
    if cached is not None:
        return cached

    if platform == "boj":
        fresh = _fetch_boj_pool(theme["boj_tag"])
    elif platform == "codeforces":
        fresh = _fetch_cf_pool(theme["cf_tag"])
    elif platform == "leetcode":
        fresh = _fetch_lc_pool(theme["lc_tag"])
    else:
        raise unsupported_platform(platform)

    bands = fresh
    # 부분 실패일 때만 만료 캐시를 본다.
    stale = None if all(fresh) else db.cache_get_stale(key)
    # 밴드별로 따로 fetch한다. 실패(빈) 밴드는 이전 캐시로 채운다. 밴드 수가 다르면(설정 변경)
    # 병합하지 않는다 — zip 은 짧은 쪽에 맞춰 자른다.
    if stale is not None and len(stale) == len(fresh):
        bands = [new_band if new_band else old_band for new_band, old_band in zip(fresh, stale)]

    # 새로 받은 밴드가 하나라도 있을 때만 저장한다. 전면 실패 시 저장하면 updated_at 이
    # 갱신되어 TTL(24시간) 동안 재시도가 멈춘다.
    if any(fresh):
        db.cache_set(key, bands)
        return bands

    return stale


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


# 응답 정렬·같은 난이도 상한에 쓰는 난이도 필드. 플랫폼마다 문제 dict 의 키가 다르다.
_DIFF_FIELD = {"boj": "tier", "codeforces": "rating", "leetcode": "tier"}


def build_theme_response(platform: str, theme: dict) -> dict:
    """풀에서 푼 문제를 제외하고 같은 난이도 PER_DIFFICULTY개·밴드당 PER_BAND개씩, 난이도 오름차순으로 응답을 만든다."""
    resp = {"theme": {"id": theme["id"], "label": theme["label"]}, "platform": platform}
    if platform not in _DIFF_FIELD:
        raise unsupported_platform(platform)
    diff_field = _DIFF_FIELD[platform]

    bands = get_theme_problem_pool(platform, theme)
    if bands is None:
        resp["problems"] = []
        resp["error"] = "문제 목록을 불러오지 못했습니다. 잠시 후 다시 시도해주세요."
        return resp

    solved = _solved_set(platform)

    problems = []
    for band in bands:
        unsolved = [p for p in band if p["id"] not in solved]
        capped = _cap_per_difficulty(unsolved, diff_field, PER_DIFFICULTY_BY_PLATFORM[platform])
        problems.extend(capped[:PER_BAND])
    problems.sort(key=lambda p: p[diff_field])

    resp["problems"] = problems
    return resp
