import re
from datetime import UTC, datetime

import db
import problem_pool
from clients import ProblemSearchError
from difficulty_levels import LEETCODE_DIFFICULTY_NAMES, TIER_NAMES
from platforms import build_unsupported_platform_error
from timestamps import parse_stored

TIER_RANGE_LOW = 1
TIER_RANGE_SAME_HIGH = 2
TIER_RANGE_HARD_LOW = 3
TIER_RANGE_HARD_HIGH = 5
SAME_PER_TAG = 1
HARD_PER_TAG = 2

CODEFORCES_RANGE_LOW = 100
CODEFORCES_RANGE_SAME_HIGH = 100
CODEFORCES_RANGE_HARD_HIGH = 500

LEETCODE_TIER_MIN, LEETCODE_TIER_MAX = 1, 3  # Easy ~ Hard

WANTED_TAG_COUNT = 3  # 추천을 채울 태그 수
MAX_TRIED_TAG_COUNT = 6  # 문제가 없는 태그를 건너뛰며 시도하는 최대 태그 수
NEAR_LEVEL_BELOW = 3  # 백준: 평균 티어 - 3 이상에서 푼 문제만 '지금 수준의 풀이'로 센다

# 추천받은 문제에 남기는 반응 — (키, 이름). 셋 다 그 문제를 다시 추천하지 않는다.
# '너무 쉬움'과 '너무 어려움'은 다음 추천의 난이도를 옮긴다.
FEEDBACKS = (("easy", "너무 쉬움"), ("hard", "너무 어려움"), ("dislike", "관심 없음"))
_LEVEL_FEEDBACK_WINDOW = 10  # 난이도에 반영하는 최근 반응 수
_MAX_LEVEL_SHIFT = 3
# 한 단계의 크기 — 백준 티어 1, CF 레이팅 100, LeetCode 난이도 한 칸.
_LEVEL_SHIFT_SIZE = {"boj": 1, "codeforces": 100, "leetcode": 1}
# 한 단계를 옮기는 데 필요한 반응 수. LeetCode 는 난이도가 셋뿐이라 두 번 모여야 옮긴다.
_FEEDBACKS_PER_SHIFT = {"boj": 1, "codeforces": 1, "leetcode": 2}

# 추천 후보가 되는 핵심 태그(코딩 테스트 단골 분야) — (검색 키, 표시 이름).
# 희귀 태그(런타임 전의 전처리·3차원 기하학 등)는 인기 문제가 거의 없어, 취약 1~3위가 되면 추천이 통째로 빈다.
# 순서는 대략 문제 수 순이다 — 한 번도 안 푼 태그끼리는 점수가 같아 이 순서로 시도한다.
# 백준 키는 solved.ac v4 /tags, CF 는 problemset 태그, LC 는 topicTag slug·이름과 2026-12 에 대조했다.
# 백준 표시 이름은 그 key 의 v4 names.ko 와 같아야 한다 — 저장된 태그 이름(v4 names.ko)을 이 이름과 직접 대조한다.
CORE_TAGS = {
    "boj": [
        ("impl", "구현"),
        ("math", "수학"),
        ("ds", "자료 구조"),
        ("graph", "그래프"),
        ("dp", "다이나믹 프로그래밍"),
        ("greedy", "그리디"),
        ("string", "문자열"),
        ("brute", "브루트포싱"),
        ("graph_traversal", "그래프 탐색"),
        ("sort", "정렬"),
        ("tree", "트리"),
        ("number_theory", "정수론"),
        ("segtree", "세그먼트 트리"),
        ("binary_search", "이분 탐색"),
        ("prefix_sum", "누적 합"),
        ("sim", "시뮬레이션"),
        ("bfs", "너비 우선 탐색"),
        ("bitmask", "비트마스킹"),
        ("shortest_path", "최단 경로"),
        ("dfs", "깊이 우선 탐색"),
        ("dsu", "분리 집합"),
        ("backtrack", "백트래킹"),
        ("pq", "우선순위 큐"),
        ("parametric_search", "매개 변수 탐색"),
        ("dnc", "분할 정복"),
        ("stack", "스택"),
        ("two_pointer", "두 포인터"),
        ("toposort", "위상 정렬"),
        ("mst", "최소 스패닝 트리"),
        ("combinatorics", "조합론"),
    ],
    "codeforces": [
        (tag, tag)
        for tag in (
            "greedy",
            "math",
            "implementation",
            "dp",
            "constructive algorithms",
            "data structures",
            "brute force",
            "binary search",
            "sortings",
            "graphs",
            "dfs and similar",
            "trees",
            "number theory",
            "combinatorics",
            "strings",
            "bitmasks",
            "two pointers",
            "dsu",
            "divide and conquer",
            "shortest paths",
            "hashing",
        )
    ],
    "leetcode": [
        ("array", "Array"),
        ("string", "String"),
        ("hash-table", "Hash Table"),
        ("math", "Math"),
        ("dynamic-programming", "Dynamic Programming"),
        ("sorting", "Sorting"),
        ("greedy", "Greedy"),
        ("binary-search", "Binary Search"),
        ("depth-first-search", "Depth-First Search"),
        ("bit-manipulation", "Bit Manipulation"),
        ("prefix-sum", "Prefix Sum"),
        ("tree", "Tree"),
        ("two-pointers", "Two Pointers"),
        ("breadth-first-search", "Breadth-First Search"),
        ("heap-priority-queue", "Heap (Priority Queue)"),
        ("simulation", "Simulation"),
        ("graph", "Graph Theory"),
        ("stack", "Stack"),
        ("binary-tree", "Binary Tree"),
        ("sliding-window", "Sliding Window"),
        ("backtracking", "Backtracking"),
        ("union-find", "Union-Find"),
        ("linked-list", "Linked List"),
        ("divide-and-conquer", "Divide and Conquer"),
        ("trie", "Trie"),
        ("shortest-path", "Shortest Path"),
        ("topological-sort", "Topological Sort"),
        ("database", "Database"),
    ],
}


def count_level_shift(platform: str, feedbacks: list[dict]) -> int:
    """최근 난이도 반응으로 옮길 단계 수. 양수면 어렵게, 음수면 쉽게 한다. feedbacks 는 최근 것부터다."""
    level_feedbacks = [row["feedback"] for row in feedbacks if row["feedback"] in ("easy", "hard")]
    recent = level_feedbacks[:_LEVEL_FEEDBACK_WINDOW]
    # int 는 0 쪽으로 버린다 — `//` 로 나누면 '너무 어려움' 하나(-1)가 -1 단계가 된다.
    shift = int((recent.count("easy") - recent.count("hard")) / _FEEDBACKS_PER_SHIFT[platform])
    return max(-_MAX_LEVEL_SHIFT, min(_MAX_LEVEL_SHIFT, shift))


def shift_average(platform: str, average: float, level_shift: int) -> float:
    """난이도 반응만큼 옮긴 평균 난이도. 플랫폼의 난이도 한계 안에 둔다."""
    low, high = problem_pool.LEVEL_LIMITS[platform]
    return max(low, min(high, average + level_shift * _LEVEL_SHIFT_SIZE[platform]))


def _build_boj_bands(average_tier: float) -> tuple[int, int, int, int]:
    """(same_min, same_max, hard_min, hard_max) — 검색 밴드와 표시 문구가 같은 값을 쓴다."""
    tier = int(average_tier)
    return (
        max(1, tier - TIER_RANGE_LOW),
        min(30, tier + TIER_RANGE_SAME_HIGH),
        min(30, tier + TIER_RANGE_HARD_LOW),
        min(30, tier + TIER_RANGE_HARD_HIGH),
    )


def _build_codeforces_bands(average_rating: float) -> tuple[int, int, int, int]:
    """(same_min, same_max, hard_min, hard_max) — 검색 밴드와 표시 문구가 같은 값을 쓴다.

    hard 구간은 same_max 다음 레이팅부터 시작한다 — 경계값이 양쪽에 걸리면 같은 문제가
    중복 추천된다. (average_rating 이 상한 근처면 same_max·hard_min 이 둘 다 3500 으로
    클램프되어 경계가 겹칠 수 있다.)
    """
    rating = int(average_rating)
    return (
        max(800, rating - CODEFORCES_RANGE_LOW),
        min(3500, rating + CODEFORCES_RANGE_SAME_HIGH),
        min(3500, rating + CODEFORCES_RANGE_SAME_HIGH + 1),
        min(3500, rating + CODEFORCES_RANGE_HARD_HIGH),
    )


def _build_leetcode_bands(average_tier: float) -> tuple[int, int, int, int]:
    """(same_min, same_max, hard_min, hard_max) — 난이도가 3단계라 same 은 평균 난이도 하나,
    hard 는 한 단계 위부터 Hard 까지다. Hard 평균이면 둘이 같은 밴드가 된다(id 로 중복 제거).
    반올림은 half-up — routes.average_difficulty 의 라벨·프런트 배지와 같은 규칙이다."""
    level = min(LEETCODE_TIER_MAX, max(LEETCODE_TIER_MIN, int(average_tier + 0.5)))
    return level, level, min(LEETCODE_TIER_MAX, level + 1), LEETCODE_TIER_MAX


def build_bands(
    platform: str, average: float, low: int | None = None, high: int | None = None
) -> tuple[int, int, int, int]:
    """(same_min, same_max, hard_min, hard_max). 범위를 안 주면 평균 난이도로 자동으로 정한다.

    범위를 주면 아래 절반이 same(쉬운 쪽), 위 절반이 hard 다. 한쪽 끝만 주면 다른 끝은 자동 범위의 끝을 쓰되,
    범위가 자동 범위의 폭보다 좁아지면 그 폭까지 넓힌다(한계에서 멈춤). 평균 10 이면 자동 범위는 9~15(폭 6)라
    최소 골드 V(11) → 11~17, 최소 다이아 V(21) → 21~27(다이아 V ~ 루비 IV)이다.
    끝값 검증은 호출부(problem_pool.check_level_range)가 한다.
    """
    if platform == "boj":
        automatic = _build_boj_bands(average)
    elif platform == "codeforces":
        automatic = _build_codeforces_bands(average)
    elif platform == "leetcode":
        automatic = _build_leetcode_bands(average)
    else:
        raise build_unsupported_platform_error(platform)
    if low is None and high is None:
        return automatic
    limit_low, limit_high = problem_pool.LEVEL_LIMITS[platform]
    width = automatic[3] - automatic[0]
    if low is None:
        low = max(limit_low, min(automatic[0], high - width))
    if high is None:
        high = min(limit_high, max(automatic[3], low + width))
    if low == high:
        return low, low, low, low
    middle = (low + high) // 2
    return low, middle, middle + 1, high


def describe_range(platform: str, band: tuple[int, int, int, int]) -> str:
    """화면의 '추천 난이도 범위' — same_min ~ hard_max."""
    low, high = band[0], band[3]
    if platform == "boj":
        return f"{TIER_NAMES.get(low, '?')} ~ {TIER_NAMES.get(high, '?')}"
    if platform == "codeforces":
        return f"CF {low} ~ CF {high}"
    if platform == "leetcode":
        return f"{LEETCODE_DIFFICULTY_NAMES[low]} ~ {LEETCODE_DIFFICULTY_NAMES[high]}"
    raise build_unsupported_platform_error(platform)


def _score_tags(tag_data: list) -> list:
    if not tag_data:
        return []

    now = datetime.now(UTC)
    max_count = max(row["solve_count"] for row in tag_data) or 1

    for row in tag_data:
        # parse_stored 로 aware 로 맞춘다. naive 로 두면 TypeError 가 난다.
        try:
            # 미래 시각(시계 되돌림·수동 편집)은 0 으로 깎는다. 음수 recency 점수는
            # 그 태그를 순위 밑으로 민다.
            row["days_since"] = max(0, (now - parse_stored(row["last_solved_at"])).days)
        except (TypeError, ValueError):
            # 값이 없거나(첫 집계 전) 형식이 깨진 경우만 — '아주 오래 전' 으로 둔다.
            row["days_since"] = 365

    # 0 으로 나누지 않는다. 전부 오늘이면 최신성으로는 우열이 없다는 뜻이라 값은 0 이 된다.
    max_days = max(1, max(row["days_since"] for row in tag_data))

    for row in tag_data:
        count_score = 1 - (row["solve_count"] / max_count)
        poor_score = row["poor_ratio"]
        recency_score = row["days_since"] / max_days
        row["weakness_score"] = count_score * 0.5 + poor_score * 0.3 + recency_score * 0.2

    tag_data.sort(key=lambda row: row["weakness_score"], reverse=True)
    return tag_data


def _find_core_search_tag(platform: str, stored_tag: str) -> str | None:
    """저장된 태그 이름이 핵심 태그면 그 검색 키, 아니면 None.

    백준은 표시 이름이나 key 와 같을 때만(대소문자 무시) 맞춘다 — solved.ac /tags 를 부르지 않으므로 그 조회가 막혀도
    풀이 기록을 잃지 않는다. slug 대조는 쓰지 않는다('트리DP'·'유향 MST' 가 dp·mst 로 잘못 맞는다).
    LC 는 이름이 바뀐 태그(Graph → Graph Theory, Union Find → Union-Find)가 옛 기록에 남아 있어 slug 로도 맞춘다.
    """
    lowered = stored_tag.lower()
    if platform == "boj":
        return next((search for search, name in CORE_TAGS["boj"] if lowered in (name.lower(), search)), None)
    slug = re.sub(r"[^a-z0-9]+", "-", lowered).strip("-")
    return next((search for search, name in CORE_TAGS[platform] if lowered == name.lower() or slug == search), None)


def get_near_level_floor(platform: str, average: float) -> int | None:
    """'지금 수준의 풀이'로 셀 최저 티어. 백준만 — CF 기록은 tier 가 0 이고, LC 는 난이도가 셋뿐이다."""
    return max(1, int(average) - NEAR_LEVEL_BELOW) if platform == "boj" else None


def build_chosen_tag_candidate(platform: str, average: float, search_tag: str) -> dict:
    """사용자가 직접 고른 분야의 후보 하나. 기록이 없어도 만든다. 핵심 태그가 아니면 ValueError."""
    name = next((name for key, name in CORE_TAGS[platform] if key == search_tag), None)
    if name is None:
        raise ValueError("추천할 수 없는 분야입니다.")
    candidates = find_weak_core_tags(platform, average)
    unsolved = {"tag": name, "search_tag": search_tag, "solve_count": 0, "last_solved_at": "", "poor_ratio": 0.0}
    return next((candidate for candidate in candidates if candidate["search_tag"] == search_tag), unsolved)


def find_weak_core_tags(platform: str, average: float) -> list[dict]:
    """취약한 순서의 핵심 태그 후보. 태그 달린 기록이 하나도 없으면 빈 목록이다.

    점수는 _score_tags 그대로(수준 근처 풀이 수 0.5 · 비효율 비율 0.3 · 마지막 기록 경과 0.2)이고,
    아직 안 푼 핵심 태그도 풀이 0개로 넣는다. 항목: tag(표시 이름)·search_tag·solve_count(수준 근처)·
    last_solved_at·poor_ratio·days_since·weakness_score.
    """
    if platform not in CORE_TAGS:
        raise build_unsupported_platform_error(platform)
    # 핵심 태그는 검색 키로 묶어 센다 — 옛 이름과 새 이름이 같은 핵심 태그면 한 태그다. 나머지는 이름 그대로.
    tag_data = db.get_tag_weakness_data(
        platform=platform,
        min_tier=get_near_level_floor(platform, average),
        tag_key=lambda name: _find_core_search_tag(platform, name) or name,
    )
    if not tag_data:
        return []
    by_search = {row["tag"]: row for row in tag_data}
    candidates = []
    for search_tag, name in CORE_TAGS[platform]:
        row = by_search.get(search_tag)
        candidates.append(
            {
                "tag": name,
                "search_tag": search_tag,
                "solve_count": row["near_count"] if row else 0,
                "last_solved_at": row["last_solved_at"] if row else "",
                "poor_ratio": row["poor_ratio"] if row else 0.0,
            }
        )
    return _score_tags(candidates)


def build_reason_text(platform: str, candidate: dict, average: float) -> str:
    """추천 이유 한 줄 — 예: 'Silver IV 이상에서 2문제 · 마지막 기록 45일 전 · 비효율 판정 50%'."""
    floor = get_near_level_floor(platform, average)
    where = f"{TIER_NAMES.get(floor, '?')} 이상에서 " if floor is not None else ""
    count = candidate["solve_count"]
    parts = [f"{where}{count}문제" if count else f"{where}푼 문제 없음"]
    if candidate["last_solved_at"]:
        parts.append(f"마지막 기록 {candidate['days_since']}일 전")
    if candidate["poor_ratio"] > 0:
        parts.append(f"비효율 판정 {round(candidate['poor_ratio'] * 100)}%")
    return " · ".join(parts)


def _get_solved_references(platform: str) -> set:
    if platform == "boj":
        return db.get_solved_problem_ids()
    return db.get_solved_references(platform)


def _format_for_display(platform: str, problem: dict) -> dict:
    """풀 항목을 화면 카드 모양으로. CF 풀은 레이팅만 담아 배지 라벨(tier_name)을 붙인다."""
    if platform == "codeforces":
        return {**problem, "tier": 0, "tier_name": f"CF {problem['rating']}"}
    return problem


def _pick(pool: list[dict] | None, exclude: set, count: int) -> list[dict]:
    """exclude 에 없는 문제를 앞에서부터 count 개 고르고, 고른 것은 exclude 에 더한다.

    고르면서 바로 더한다 — 백준 풀은 인접 그룹 캐시를 이어 붙여, 경계를 넘어 티어가 바뀐 같은 문제가
    두 번 들어 있을 수 있다(themes.merge_theme_problems 와 같은 사정)."""
    picked = []
    for problem in pool or []:
        if len(picked) == count:
            break
        if problem["id"] not in exclude:
            picked.append(problem)
            exclude.add(problem["id"])
    return picked


def get_recommendations(
    candidates: list[dict],
    platform: str,
    band: tuple[int, int, int, int],
    extra_exclude: set | None = None,
    *,
    average: float,
    tag_share: int = 1,
) -> list[dict]:
    """취약한 후보부터 태그마다 쉬운 쪽(same) SAME_PER_TAG 개, 어려운 쪽(hard) HARD_PER_TAG 개를 고른다.

    안 푼 문제가 없는 태그는 건너뛰고 다음 후보로 넘어간다 — WANTED_TAG_COUNT 개를 채우거나 MAX_TRIED_TAG_COUNT 개를
    시도하면 멈춘다.
    태그가 여럿인 문제가 두 태그에 같이 나오지 않게, 앞 태그에서 고른 문제는 뒤 태그에서 뺀다.
    tag_share 를 주면 태그마다 그 배수만큼 고른다 — 분야 하나만 고른 추천도 문제 수가 같게 할 때 쓴다.
    문제 풀은 problem_pool(그룹 캐시)에서 가져온다. 시도한 태그의 풀을 하나도 못 가져왔으면 ProblemSearchError.
    """
    same_low, same_high, hard_low, hard_high = band
    exclude = _get_solved_references(platform) | (extra_exclude or set())  # 고른 문제를 더해 간다
    recommendations = []
    tried = failed = 0
    for candidate in candidates[:MAX_TRIED_TAG_COUNT]:
        if len(recommendations) >= WANTED_TAG_COUNT:
            break
        tried += 1
        same_pool = problem_pool.get_pool(platform, candidate["search_tag"], same_low, same_high)
        hard_pool = problem_pool.get_pool(platform, candidate["search_tag"], hard_low, hard_high)
        if same_pool is None and hard_pool is None:
            failed += 1
            continue
        same = _pick(same_pool, exclude, SAME_PER_TAG * tag_share)
        hard = _pick(hard_pool, exclude, HARD_PER_TAG * tag_share)
        if not same and not hard:
            continue
        recommendations.append(
            {
                "tag": candidate["tag"],
                "tag_key": candidate["search_tag"],
                "reason": build_reason_text(platform, candidate, average),
                "problems": [_format_for_display(platform, problem) for problem in same + hard],
            }
        )
    if tried and failed == tried:
        raise ProblemSearchError("문제 검색에 실패했습니다.")
    return recommendations
