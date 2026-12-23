"""추천이 쓰는 사이트별 핵심 태그와, 세 사이트를 한 이름으로 거르는 공통 태그.

백준 키는 solved.ac v4 태그 key, Codeforces 는 problemset 태그 이름, LeetCode 는 topicTag slug 다.
"""

from definitions.platforms import PLATFORM_LABELS

# 추천 후보가 되는 핵심 태그(코딩 테스트 단골 분야) — (검색 키, 표시 이름). 희귀 태그는 인기 문제가 거의 없어
# 넣지 않는다. 순서는 대략 문제 수 순이다 — 한 번도 안 푼 태그끼리는 점수가 같아 이 순서로 시도한다.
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

# 세 사이트의 같은 분야 — (키, 이름, 사이트별 태그 키). 키가 없는 사이트에는 그 분야가 없다(SQL 은 LeetCode 뿐).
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
    if platform and any(tag == key for key, _name in CORE_TAGS[platform]):
        return {platform: tag}
    keys = next((keys for key, _name, keys in COMMON_TAGS if key == tag), None)
    if keys is None:
        raise ValueError("고를 수 없는 태그입니다.")
    if platform and platform not in keys:
        raise ValueError(f"{PLATFORM_LABELS[platform]}에는 없는 태그입니다.")
    return {platform: keys[platform]} if platform else keys
