"""세 사이트를 한 이름으로 거르는 태그 — 같은 분야라도 사이트마다 태그 키가 다르다.

백준 키는 solved.ac v4 태그 key, Codeforces 는 problemset 태그 이름, LeetCode 는 topicTag slug 다.
"""

import recommender
from platforms import PLATFORM_LABELS

# (키, 이름, 사이트별 태그 키). 키가 없는 사이트에는 그 분야가 없다(SQL 은 LeetCode 뿐).
COMMON_TAGS = (
    ("impl", "구현", {"boj": "impl", "codeforces": "implementation", "leetcode": "simulation"}),
    ("math", "수학", {"boj": "math", "codeforces": "math", "leetcode": "math"}),
    ("dp", "다이나믹 프로그래밍", {"boj": "dp", "codeforces": "dp", "leetcode": "dynamic-programming"}),
    ("greedy", "그리디", {"boj": "greedy", "codeforces": "greedy", "leetcode": "greedy"}),
    ("ds", "자료 구조", {"boj": "ds", "codeforces": "data structures", "leetcode": "hash-table"}),
    ("graph", "그래프", {"boj": "graph", "codeforces": "graphs", "leetcode": "graph"}),
    ("string", "문자열", {"boj": "string", "codeforces": "strings", "leetcode": "string"}),
    ("brute", "완전 탐색", {"boj": "brute", "codeforces": "brute force", "leetcode": "backtracking"}),
    ("sort", "정렬", {"boj": "sort", "codeforces": "sortings", "leetcode": "sorting"}),
    ("tree", "트리", {"boj": "tree", "codeforces": "trees", "leetcode": "tree"}),
    ("dfs", "깊이 우선 탐색", {"boj": "dfs", "codeforces": "dfs and similar", "leetcode": "depth-first-search"}),
    (
        "binary_search",
        "이분 탐색",
        {"boj": "binary_search", "codeforces": "binary search", "leetcode": "binary-search"},
    ),
    (
        "shortest_path",
        "최단 경로",
        {"boj": "shortest_path", "codeforces": "shortest paths", "leetcode": "shortest-path"},
    ),
    ("two_pointer", "두 포인터", {"boj": "two_pointer", "codeforces": "two pointers", "leetcode": "two-pointers"}),
    ("bitmask", "비트마스킹", {"boj": "bitmask", "codeforces": "bitmasks", "leetcode": "bit-manipulation"}),
    ("dsu", "분리 집합", {"boj": "dsu", "codeforces": "dsu", "leetcode": "union-find"}),
    ("dnc", "분할 정복", {"boj": "dnc", "codeforces": "divide and conquer", "leetcode": "divide-and-conquer"}),
    ("number_theory", "정수론", {"boj": "number_theory", "codeforces": "number theory", "leetcode": "number-theory"}),
    ("combinatorics", "조합론", {"boj": "combinatorics", "codeforces": "combinatorics", "leetcode": "combinatorics"}),
    ("sql", "SQL", {"leetcode": "database"}),
)


def resolve_tag_keys(platform: str, tag: str) -> dict[str, str]:
    """고른 태그의 사이트별 키. 사이트를 골랐으면 그 사이트의 핵심 태그도 받는다. 모르는 태그는 ValueError."""
    if platform and any(tag == key for key, _name in recommender.CORE_TAGS[platform]):
        return {platform: tag}
    keys = next((keys for key, _name, keys in COMMON_TAGS if key == tag), None)
    if keys is None:
        raise ValueError("고를 수 없는 태그입니다.")
    if platform and platform not in keys:
        raise ValueError(f"{PLATFORM_LABELS[platform]}에는 없는 태그입니다.")
    return {platform: keys[platform]} if platform else keys
