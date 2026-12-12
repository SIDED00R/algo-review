from fastapi import HTTPException

from config import settings

IS_DEMO = settings.demo_mode


def demo_block(message: str = "데모 버전에서는 지원되지 않는 기능입니다."):
    raise HTTPException(status_code=403, detail=f"[데모] {message}")


DEMO_PROBLEM_INFO = {
    "id": 1929,
    "platform": "boj",
    "problem_ref": "1929",
    "title": "소수 구하기",
    "tier": 7,
    "tier_name": "Silver IV",
    "tags": ["수학", "정수론", "소수 판별"],
}

DEMO_REVIEW_RESULT = {
    "efficiency": "ok",
    "complexity": "O(N√N)",
    "better_algorithm": "에라토스테네스의 체(Sieve of Eratosthenes)를 사용하면 O(N log log N)으로 개선 가능합니다.",
    "feedback": (
        "**전체 평가**\n"
        "기본적인 소수 판별 로직은 정확하게 구현되어 있습니다. "
        "각 수에 대해 √N까지만 나눠보는 최적화도 적용되어 있어 순수 브루트포스보다 효율적입니다.\n\n"
        "**개선 포인트**\n"
        "현재 코드는 M~N 범위의 각 숫자마다 소수 판별을 독립적으로 수행합니다. "
        "에라토스테네스의 체를 사용하면 한 번의 순회로 N까지의 모든 소수를 미리 구해둔 뒤 "
        "O(1)로 판별할 수 있어 훨씬 효율적입니다.\n\n"
        "**코드 스타일**\n"
        "변수명이 직관적이고 코드 흐름이 읽기 쉽습니다. "
        "is_prime 함수로 분리한 점도 좋은 패턴입니다."
    ),
    "strengths": [
        "√N 최적화가 올바르게 적용되어 있습니다",
        "함수 분리로 가독성이 높습니다",
    ],
    "weaknesses": [
        "N이 클수록 에라토스테네스의 체 대비 성능 차이가 커집니다",
    ],
}

DEMO_CF_PROBLEM = {
    "title": "Watermelon",
    "time_limit": "1 seconds",
    "memory_limit": "256 megabytes",
    "statement_sections_ko": {
        "statement": (
            "피트와 빌리는 수박 한 통을 샀습니다. "
            "두 사람은 수박을 정확히 두 부분으로 나누고 싶습니다. "
            "두 부분 모두 짝수 무게여야 하며, 각 부분은 비어 있지 않아야 합니다.\n\n"
            "수박의 무게가 $w$일 때, 이런 분할이 가능한지 판단하세요."
        ),
        "input": "첫 번째 줄에 수박의 무게 $w$가 주어집니다 ($1 \\le w \\le 100$).",
        "output": "분할이 가능하면 `YES`, 불가능하면 `NO`를 출력하세요.",
        "note": "$w = 8$이면 $2 + 6$ 또는 $4 + 4$ 등으로 나눌 수 있습니다.",
    },
    "samples": [
        {"input": "8", "output": "YES"},
        {"input": "1", "output": "NO"},
    ],
    "url": "https://codeforces.com/problemset/problem/4/A",
    "contest_id": "4",
    "index": "A",
}

# /api/problem/boj 응답과 같은 모양 — DEMO_PROBLEM_INFO(1929) 문제다.
DEMO_BOJ_PROBLEM = {
    "problem_id": 1929,
    "title": "소수 구하기",
    "time_limit": "2 초",
    "memory_limit": "256 MB",
    "statement_sections_html": {
        "statement": "<p>M이상 N이하의 소수를 모두 출력하는 프로그램을 작성하시오.</p>",
        "input": ("<p>첫째 줄에 자연수 M과 N이 빈 칸을 사이에 두고 주어진다. (1 ≤ M ≤ N ≤ 1,000,000) "
                  "M이상 N이하의 소수가 하나 이상 있는 입력만 주어진다.</p>"),
        "output": "<p>한 줄에 하나씩, 증가하는 순서대로 소수를 출력한다.</p>",
        "limit": "",
        "hint": "",
    },
    "statement_sections_ko": {
        "statement": "M이상 N이하의 소수를 모두 출력하는 프로그램을 작성하시오.",
        "input": ("첫째 줄에 자연수 M과 N이 빈 칸을 사이에 두고 주어진다. (1 ≤ M ≤ N ≤ 1,000,000) "
                  "M이상 N이하의 소수가 하나 이상 있는 입력만 주어진다."),
        "output": "한 줄에 하나씩, 증가하는 순서대로 소수를 출력한다.",
        "limit": "",
        "hint": "",
    },
    "samples": [
        {"input": "3 16", "output": "3\n5\n7\n11\n13"},
    ],
    "url": "https://www.acmicpc.net/problem/1929",
}

# 추천 데모 — 키 집합은 routes/recommend.py 실제 응답과 같다. range 는 평균(DEMO_RECOMMEND_AVG)의 자동 범위다.
DEMO_RECOMMEND_AVG = {"boj": 11, "codeforces": 1200, "leetcode": 2}

DEMO_RECOMMENDATIONS = {
    "avg_tier": 0,
    "tier_name": "CF 1200",
    "tier_range": "CF 1100 ~ CF 1700",
    "range": {"min": 1100, "max": 1700},
    "weak_tags": ["greedy", "dp", "graphs"],
    "error": "",
    "empty_reason": "",
    "recommendations": [
        {
            "tag": "greedy",
            "tag_key": "greedy",
            "reason": "2문제 · 마지막 기록 38일 전 · 비효율 판정 50%",
            "problems": [
                {
                    "id": "1285C",
                    "title": "Fadi and LCM",
                    "rating": 1400,
                    "tier": 0,
                    "tier_name": "CF 1400",
                    "url": "https://codeforces.com/problemset/problem/1285/C",
                },
                {
                    "id": "1399C",
                    "title": "Boats Competition",
                    "rating": 1300,
                    "tier": 0,
                    "tier_name": "CF 1300",
                    "url": "https://codeforces.com/problemset/problem/1399/C",
                },
            ],
        },
        {
            "tag": "dp",
            "tag_key": "dp",
            "reason": "1문제 · 마지막 기록 61일 전",
            "problems": [
                {
                    "id": "837D",
                    "title": "Round Subset",
                    "rating": 1700,
                    "tier": 0,
                    "tier_name": "CF 1700",
                    "url": "https://codeforces.com/problemset/problem/837/D",
                },
                {
                    "id": "1513C",
                    "title": "Add One",
                    "rating": 1400,
                    "tier": 0,
                    "tier_name": "CF 1400",
                    "url": "https://codeforces.com/problemset/problem/1513/C",
                },
            ],
        },
        {
            "tag": "graphs",
            "tag_key": "graphs",
            "reason": "푼 문제 없음",
            "problems": [
                {
                    "id": "580C",
                    "title": "Kefa and Park",
                    "rating": 1500,
                    "tier": 0,
                    "tier_name": "CF 1500",
                    "url": "https://codeforces.com/problemset/problem/580/C",
                },
            ],
        },
    ],
}

DEMO_LC_PROBLEM = {
    "title": "Two Sum",
    "problem_id": 1,
    "difficulty": "Easy",
    "tier": 1,
    "category": "Algorithms",
    "is_paid_only": False,
    "tags": ["Array", "Hash Table"],
    "content_html_ko": (
        "<p>정수 배열 <code>nums</code>와 정수 <code>target</code>이 주어질 때, 두 수의 합이 "
        "<code>target</code>이 되는 두 원소의 <em>인덱스</em>를 반환하세요.</p>"
        "<p>각 입력에는 정확히 하나의 답이 있으며, 같은 원소를 두 번 쓸 수 없습니다.</p>"
        "<pre>입력: nums = [2,7,11,15], target = 9\n출력: [0,1]</pre>"
    ),
    "url": "https://leetcode.com/problems/two-sum/",
    "translated": True,
    "statement_text_ko": (
        "정수 배열 nums와 정수 target이 주어질 때, 두 수의 합이 target이 되는 두 원소의 인덱스를 반환하세요.\n"
        "각 입력에는 정확히 하나의 답이 있으며, 같은 원소를 두 번 쓸 수 없습니다.\n\n"
        "입력: nums = [2,7,11,15], target = 9\n출력: [0,1]"
    ),
    "code_snippets": {
        "python3": "class Solution:\n    def twoSum(self, nums: List[int], target: int) -> List[int]:\n        ",
        "cpp": ("class Solution {\npublic:\n"
                "    vector<int> twoSum(vector<int>& nums, int target) {\n        \n    }\n};"),
    },
}

DEMO_RECOMMENDATIONS_LC = {
    "avg_tier": 2,
    "tier_name": "LeetCode Medium",
    "tier_range": "Medium ~ Hard",
    "range": {"min": 2, "max": 3},
    "weak_tags": ["Dynamic Programming", "Database", "Graph"],
    "error": "",
    "empty_reason": "",
    "recommendations": [
        {
            "tag": "Dynamic Programming",
            "tag_key": "Dynamic Programming",
            "reason": "1문제 · 마지막 기록 24일 전 · 비효율 판정 100%",
            "problems": [
                {"id": "coin-change", "problem_id": 322, "title": "Coin Change", "tier": 2, "tier_name": "Medium",
                 "url": "https://leetcode.com/problems/coin-change/"},
                {"id": "edit-distance", "problem_id": 72, "title": "Edit Distance", "tier": 3, "tier_name": "Hard",
                 "url": "https://leetcode.com/problems/edit-distance/"},
            ],
        },
        {
            "tag": "Database",
            "tag_key": "Database",
            "reason": "푼 문제 없음",
            "problems": [
                {"id": "department-highest-salary", "problem_id": 184, "title": "Department Highest Salary",
                 "tier": 2, "tier_name": "Medium", "url": "https://leetcode.com/problems/department-highest-salary/"},
                {"id": "trips-and-users", "problem_id": 262, "title": "Trips and Users", "tier": 3,
                 "tier_name": "Hard", "url": "https://leetcode.com/problems/trips-and-users/"},
            ],
        },
        {
            "tag": "Graph",
            "tag_key": "Graph",
            "reason": "푼 문제 없음",
            "problems": [
                {"id": "course-schedule", "problem_id": 207, "title": "Course Schedule", "tier": 2,
                 "tier_name": "Medium", "url": "https://leetcode.com/problems/course-schedule/"},
            ],
        },
    ],
}

DEMO_RECOMMENDATIONS_BOJ = {
    "avg_tier": 11,
    "tier_name": "Gold V",
    "tier_range": "Silver I ~ Platinum V",
    "range": {"min": 10, "max": 16},
    "weak_tags": ["다이나믹 프로그래밍", "그래프 이론", "그리디 알고리즘"],
    "error": "",
    "empty_reason": "",
    "recommendations": [
        {
            "tag": "다이나믹 프로그래밍",
            "tag_key": "dp",
            "reason": "Silver III 이상에서 1문제 · 마지막 기록 52일 전 · 비효율 판정 100%",
            "problems": [
                {"id": 1932, "title": "정수 삼각형", "tier": 10, "tier_name": "Silver I"},
                {"id": 9251, "title": "LCS", "tier": 11, "tier_name": "Gold V"},
            ],
        },
        {
            "tag": "그래프 이론",
            "tag_key": "graphs",
            "reason": "Silver III 이상에서 2문제 · 마지막 기록 90일 전",
            "problems": [
                {"id": 1753, "title": "최단경로", "tier": 12, "tier_name": "Gold IV"},
                {"id": 1197, "title": "최소 스패닝 트리", "tier": 12, "tier_name": "Gold IV"},
            ],
        },
        {
            "tag": "그리디 알고리즘",
            "tag_key": "greedy",
            "reason": "Silver III 이상에서 푼 문제 없음",
            "problems": [
                {"id": 1931, "title": "회의실 배정", "tier": 10, "tier_name": "Silver I"},
            ],
        },
    ],
}

# 테마 데모 데이터 — 테마당 대표 문제 3개(쉬움→어려움 사다리), 플랫폼 네이티브 난이도.
DEMO_THEME_LIST = [
    {"id": "dp", "label": "다이나믹 프로그래밍"},
    {"id": "greedy", "label": "그리디 알고리즘"},
    {"id": "graphs", "label": "그래프 이론"},
    {"id": "data-structures", "label": "자료 구조"},
]

_DEMO_THEME_LABELS = {t["id"]: t["label"] for t in DEMO_THEME_LIST}


def _demo_theme_response(platform: str, theme_id: str, problems: list[dict]) -> dict:
    return {
        "theme": {"id": theme_id, "label": _DEMO_THEME_LABELS[theme_id]},
        "platform": platform,
        "problems": problems,
    }


DEMO_THEME_PROBLEMS = {
    ("codeforces", "dp"): _demo_theme_response("codeforces", "dp", [
        {"id": "996A", "title": "Hit the Lottery", "rating": 800},
        {"id": "189A", "title": "Cut Ribbon", "rating": 1300},
        {"id": "466C", "title": "Number of Ways", "rating": 1700},
    ]),
    ("codeforces", "greedy"): _demo_theme_response("codeforces", "greedy", [
        {"id": "231A", "title": "Team", "rating": 800},
        {"id": "514A", "title": "Chewbacca and Number", "rating": 1200},
        {"id": "1365D", "title": "Solve The Maze", "rating": 1700},
    ]),
    ("codeforces", "graphs"): _demo_theme_response("codeforces", "graphs", [
        {"id": "500A", "title": "New Year Transportation", "rating": 1000},
        {"id": "520B", "title": "Two Buttons", "rating": 1400},
        {"id": "20C", "title": "Dijkstra?", "rating": 1900},
    ]),
    ("codeforces", "data-structures"): _demo_theme_response("codeforces", "data-structures", [
        {"id": "1703B", "title": "ICPC Balloons", "rating": 800},
        {"id": "4C", "title": "Registration System", "rating": 1300},
        {"id": "466C", "title": "Number of Ways", "rating": 1700},
    ]),
    ("boj", "dp"): _demo_theme_response("boj", "dp", [
        {"id": 2839, "title": "설탕 배달", "tier": 7, "tier_name": "Silver IV"},
        {"id": 1149, "title": "RGB거리", "tier": 10, "tier_name": "Silver I"},
        {"id": 2098, "title": "외판원 순회", "tier": 15, "tier_name": "Gold I"},
    ]),
    ("boj", "greedy"): _demo_theme_response("boj", "greedy", [
        {"id": 2839, "title": "설탕 배달", "tier": 7, "tier_name": "Silver IV"},
        {"id": 1931, "title": "회의실 배정", "tier": 11, "tier_name": "Gold V"},
        {"id": 1202, "title": "보석 도둑", "tier": 14, "tier_name": "Gold II"},
    ]),
    ("boj", "graphs"): _demo_theme_response("boj", "graphs", [
        {"id": 2606, "title": "바이러스", "tier": 8, "tier_name": "Silver III"},
        {"id": 1260, "title": "DFS와 BFS", "tier": 9, "tier_name": "Silver II"},
        {"id": 13460, "title": "구슬 탈출 2", "tier": 15, "tier_name": "Gold I"},
    ]),
    ("boj", "data-structures"): _demo_theme_response("boj", "data-structures", [
        {"id": 9012, "title": "괄호", "tier": 7, "tier_name": "Silver IV"},
        {"id": 1874, "title": "스택 수열", "tier": 9, "tier_name": "Silver II"},
        {"id": 1655, "title": "가운데를 말해요", "tier": 14, "tier_name": "Gold II"},
    ]),
    ("leetcode", "dp"): _demo_theme_response("leetcode", "dp", [
        {"id": "climbing-stairs", "problem_id": 70, "title": "Climbing Stairs", "tier": 1, "tier_name": "Easy"},
        {"id": "coin-change", "problem_id": 322, "title": "Coin Change", "tier": 2, "tier_name": "Medium"},
        {"id": "edit-distance", "problem_id": 72, "title": "Edit Distance", "tier": 3, "tier_name": "Hard"},
    ]),
    ("leetcode", "greedy"): _demo_theme_response("leetcode", "greedy", [
        {"id": "assign-cookies", "problem_id": 455, "title": "Assign Cookies", "tier": 1, "tier_name": "Easy"},
        {"id": "jump-game", "problem_id": 55, "title": "Jump Game", "tier": 2, "tier_name": "Medium"},
        {"id": "candy", "problem_id": 135, "title": "Candy", "tier": 3, "tier_name": "Hard"},
    ]),
    ("leetcode", "graphs"): _demo_theme_response("leetcode", "graphs", [
        {"id": "find-center-of-star-graph", "problem_id": 1791, "title": "Find Center of Star Graph",
         "tier": 1, "tier_name": "Easy"},
        {"id": "course-schedule", "problem_id": 207, "title": "Course Schedule", "tier": 2, "tier_name": "Medium"},
        {"id": "alien-dictionary-ii", "problem_id": 269, "title": "Alien Dictionary", "tier": 3, "tier_name": "Hard"},
    ]),
    ("leetcode", "data-structures"): _demo_theme_response("leetcode", "data-structures", [
        {"id": "two-sum", "problem_id": 1, "title": "Two Sum", "tier": 1, "tier_name": "Easy"},
        {"id": "lru-cache", "problem_id": 146, "title": "LRU Cache", "tier": 2, "tier_name": "Medium"},
        {"id": "first-missing-positive", "problem_id": 41, "title": "First Missing Positive",
         "tier": 3, "tier_name": "Hard"},
    ]),
}

# 문제 뷰어 질문의 데모 답. 데모 뷰어는 플랫폼마다 문제 하나(CF 는 DEMO_CF_PROBLEM, LeetCode 는
# DEMO_LC_PROBLEM, 백준은 DEMO_BOJ_PROBLEM)만 돌려주므로 그 문제에 맞춘다.
DEMO_PROBLEM_ANSWERS = {
    "codeforces": (
        "**접근 힌트**\n\n"
        "두 조각이 모두 짝수여야 하므로 전체 무게 $w$ 도 짝수여야 합니다. "
        "다만 $w = 2$ 이면 $1 + 1$ 로만 나뉘어 둘 다 홀수가 됩니다.\n\n"
        "→ $w$ 가 짝수이면서 $w > 2$ 인지 확인해 보세요.\n\n"
        "_(데모 버전의 고정 답변입니다.)_"
    ),
    "leetcode": (
        "**접근 힌트**\n\n"
        "배열을 한 번 훑으면서 지금까지 본 값과 그 인덱스를 해시맵에 기록해 보세요. "
        "현재 값 $x$ 에 대해 $target - x$ 가 이미 맵에 있으면 그 두 인덱스가 답입니다.\n\n"
        "→ 이렇게 하면 $O(n)$ 에 풀 수 있습니다.\n\n"
        "_(데모 버전의 고정 답변입니다.)_"
    ),
    "boj": (
        "**접근 힌트**\n\n"
        "수마다 $\\sqrt{N}$ 까지 나눠 보는 방식은 $N = 1{,}000{,}000$ 에서 느릴 수 있습니다. "
        "에라토스테네스의 체로 $N$ 까지의 소수를 한 번에 표시해 두고 $M$ 부터 출력해 보세요.\n\n"
        "→ $O(N \\log \\log N)$ 에 풀 수 있습니다.\n\n"
        "_(데모 버전의 고정 답변입니다.)_"
    ),
}

DEMO_GITHUB_STATUS = {
    "connected": True,
    "username": "demo_user",
    "target_repo": "demo_user/algorithm-solutions",
}

DEMO_REPOS = [
    {"full_name": "demo_user/algorithm-solutions", "private": False},
    {"full_name": "demo_user/competitive-programming", "private": False},
]

DEMO_REPORT = (
    "## 강점 영역\n"
    "- **그리디 / 정렬**: ATM, 보물 등에서 정렬 기반 그리디 아이디어를 정확히 적용하고 있습니다.\n"
    "- **그래프 탐색(DFS/BFS)**: DFS와 BFS, 미로 탐색에서 방문 관리와 탐색 순서를 안정적으로 구현합니다.\n\n"
    "## 취약 영역\n"
    "- **다이나믹 프로그래밍**: 피보나치 함수·파도반 수열에서 재귀에 머물러 메모이제이션/반복 DP 전환이 더디게 나타납니다.\n"
    "- **시간복잡도 최적화**: list.pop(0) 사용 등 자료구조 선택에서 불필요한 비용이 반복됩니다.\n\n"
    "## 학습 우선순위\n"
    "1. 점화식 도출 → 반복 DP 구현 패턴을 집중적으로 연습하세요.\n"
    "2. deque, 누적합 등 상수 시간 최적화 도구를 손에 익히세요.\n\n"
    "## 성장 방향\n"
    "기본기는 탄탄하므로, DP와 자료구조 최적화를 보완하면 Gold 상위 난이도로 무리 없이 올라갈 수 있습니다."
)
