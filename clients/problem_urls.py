"""플랫폼과 문제 식별자로 문제 페이지 URL 을 만든다."""

from clients.codeforces import build_codeforces_problem_url
from clients.leetcode import build_leetcode_problem_url
from platforms import unsupported_platform


def get_problem_url(platform: str, problem_reference: str | int) -> str:
    platform = (platform or "boj").lower()
    if platform == "codeforces":
        return build_codeforces_problem_url(str(problem_reference))
    if platform == "boj":
        return f"https://boj.kr/{problem_reference}"
    if platform == "leetcode":
        return build_leetcode_problem_url(str(problem_reference))
    raise unsupported_platform(platform)
