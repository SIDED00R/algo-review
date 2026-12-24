"""플랫폼과 문제 식별자로 문제 페이지 URL 을 만든다."""

from clients.boj_problem import build_boj_problem_url
from clients.codeforces import build_codeforces_problem_url
from clients.leetcode import build_leetcode_problem_url
from definitions.platforms import build_unsupported_platform_error


def get_problem_url(platform: str, problem_reference: str | int) -> str:
    """플랫폼에 맞는 문제 페이지 URL 을 만든다. platform 이 비면 백준이고, 지원하지 않는 값은 ValueError."""
    platform = (platform or "boj").lower()
    if platform == "codeforces":
        return build_codeforces_problem_url(str(problem_reference))
    if platform == "boj":
        return build_boj_problem_url(problem_reference)
    if platform == "leetcode":
        return build_leetcode_problem_url(str(problem_reference))
    raise build_unsupported_platform_error(platform)
