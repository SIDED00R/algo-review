"""플랫폼 × 태그 × 난이도 그룹 단위 문제 풀.

외부 검색 결과(푼 문제를 빼기 전 원본)를 그룹마다 DB 캐시에 하루 담는다. 원본이라 사용자 상태와
무관하게 캐시가 안정적이다.
"""

import time

import db
from clients import (
    ProblemSearchError,
    search_codeforces_problems_by_tag,
    search_leetcode_problems_by_tag,
    search_problems_by_tag,
)
from platforms import build_unsupported_platform_error

CACHE_TTL_SECONDS = 24 * 3600  # 대표 문제 목록은 하루면 충분
POOL_PER_DIFFICULTY = 20  # 같은 난이도에서 담는 수 — 많이 푼 사용자가 상위를 다 풀었어도 남을 여유분

# 문제 dict 에서 난이도를 담은 키. 플랫폼마다 다르다.
DIFFICULTY_FIELD = {"boj": "tier", "codeforces": "rating", "leetcode": "tier"}

# 백준 그룹 = 티어 다섯 개(브론즈~루비). 그룹마다 solved.ac 를 한 번 검색한다(한 페이지 50개).
# 세 번째 값은 그 그룹의 최소 풀이자 수다. 높은 티어는 푼 사람이 적어 1000 으로 두면 후보가 몇 개뿐이다.
# 2026-12 실측 — 1000명 이상: 플래 그리디 9개, P3~D3 DP 7개. 낮춘 하한: 플래 200 그리디·문자열 50개,
# 다이아 100 최단 경로 8개·그리디 29개·자료 구조 50개, 루비 30 그리디 13개.
BOJ_GROUPS = [(1, 5, 1000), (6, 10, 1000), (11, 15, 1000), (16, 20, 200), (21, 25, 100), (26, 30, 30)]
_BOJ_MIN_SOLVED = {(low, high): min_solved for low, high, min_solved in BOJ_GROUPS}
# CF·LC 는 프로세스 스냅샷을 거르므로 그룹이 하나다.
CODEFORCES_GROUP = (800, 3500)
LEETCODE_GROUP = (1, 3)

# 요청으로 고를 수 있는 난이도 끝값(백준 티어 1~30 / CF 레이팅 / LC Easy~Hard). 테마·추천 범위 검증이 함께 쓴다.
LEVEL_LIMITS = {"boj": (1, 30), "codeforces": (800, 3500), "leetcode": (1, 3)}

# 외부 검색이 실패하면 이 시간 동안 그 플랫폼은 검색하지 않고 만료 캐시로 답한다. 실패가 타임아웃이면
# 그룹마다 기다려(solved.ac 10초·CF 30초) 테마 여러 개 요청이 수 분 걸린다. 프로세스 메모라 DB 에 남지 않는다.
FAILURE_BACKOFF_SECONDS = 60
_failed_at: dict[str, float] = {}


def get_groups(platform: str) -> list[tuple[int, int]]:
    if platform == "boj":
        return list(_BOJ_MIN_SOLVED)
    if platform == "codeforces":
        return [CODEFORCES_GROUP]
    if platform == "leetcode":
        return [LEETCODE_GROUP]
    raise build_unsupported_platform_error(platform)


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


def get_groups_in_range(platform: str, low: int, high: int) -> list[tuple[int, int]]:
    """[low, high] 와 겹치는 그룹."""
    return [group for group in get_groups(platform) if group[0] <= high and low <= group[1]]


def cap_per_difficulty(problems: list[dict], difficulty_field: str, cap: int) -> list[dict]:
    """입력 순서를 유지하며 같은 난이도 값은 앞에서부터 cap개까지만 남긴다."""
    counts: dict = {}
    kept = []
    for problem in problems:
        level = problem[difficulty_field]
        if counts.get(level, 0) < cap:
            counts[level] = counts.get(level, 0) + 1
            kept.append(problem)
    return kept


def filter_range(platform: str, problems: list[dict], low: int, high: int) -> list[dict]:
    difficulty_field = DIFFICULTY_FIELD[platform]
    return [problem for problem in problems if low <= problem[difficulty_field] <= high]


def _build_cache_key(platform: str, tag: str, group: tuple[int, int]) -> str:
    return f"pool:v1:{platform}:{tag}:{group[0]}-{group[1]}"


def _fetch(platform: str, tag: str, group: tuple[int, int]) -> list[dict]:
    """외부 검색 1회(최다 풀이순). 실패는 ProblemSearchError 로 올린다."""
    low, high = group
    if platform == "boj":
        found = search_problems_by_tag(tag, low, high, exclude_ids=set(), min_solved=_BOJ_MIN_SOLVED[group])
    elif platform == "codeforces":
        found = [
            {"id": problem["id"], "title": problem["title"], "rating": problem["rating"]}
            for problem in search_codeforces_problems_by_tag(tag, low, high, exclude_references=set())
        ]
    elif platform == "leetcode":
        found = search_leetcode_problems_by_tag(tag, low, high, set())
    else:
        raise build_unsupported_platform_error(platform)
    return cap_per_difficulty(found, DIFFICULTY_FIELD[platform], POOL_PER_DIFFICULTY)


def is_group_fresh(platform: str, tag: str, group: tuple[int, int]) -> bool:
    """캐시가 신선해 get_group 이 외부 호출 없이 통과하는지."""
    return db.get_cache(_build_cache_key(platform, tag, group), CACHE_TTL_SECONDS) is not None


def get_group(platform: str, tag: str, group: tuple[int, int]) -> list[dict] | None:
    """그룹 풀. 신선한 캐시 → 외부 검색 → 검색 실패 시 만료 캐시. 셋 다 없으면 None.
    검색이 성공해 0개면 빈 목록을 그대로 캐시한다 — 그 그룹에 조건에 맞는 문제가 없다는 결과다.
    그 플랫폼의 검색이 FAILURE_BACKOFF_SECONDS 안에 실패했으면 검색하지 않고 만료 캐시로 답한다."""
    key = _build_cache_key(platform, tag, group)
    cached = db.get_cache(key, CACHE_TTL_SECONDS)
    if cached is not None:
        return cached
    failed_at = _failed_at.get(platform)
    if failed_at is not None and time.monotonic() - failed_at < FAILURE_BACKOFF_SECONDS:
        return db.get_stale_cache(key)
    try:
        fresh = _fetch(platform, tag, group)
    except ProblemSearchError:
        _failed_at[platform] = time.monotonic()
        # 실패는 DB 에 저장하지 않는다. 저장하면 updated_at 이 갱신돼 TTL(24시간) 동안 재시도가 멈춘다.
        return db.get_stale_cache(key)
    db.set_cache(key, fresh)
    return fresh


def get_pool(platform: str, tag: str, low: int, high: int) -> list[dict] | None:
    """[low, high] 난이도의 문제. 그룹은 난이도 오름차순, 그룹 안은 풀이 수 내림차순이다.
    겹치는 그룹을 하나도 못 가져왔으면 None — 호출부가 '문제 없음'과 '불러오기 실패'를 가른다."""
    found = None
    for group in get_groups_in_range(platform, low, high):
        items = get_group(platform, tag, group)
        if items is None:
            continue
        found = (found or []) + filter_range(platform, items, low, high)
    return found
