"""/api/problem/codeforces 는 실패한 수집을 진행 중 작업 맵에도 DB 저장본에도 남기지 않는다.

실패한 작업이 맵에 남으면 같은 문제의 다음 요청이 그 실패를 다시 받아 그 문제가 영구 실패로 굳는다.
"""

import requests

from clients import codeforces_problem
from routes import problem_codeforces
from routes.problem_cache import viewer_cache

# 본문 섹션이 비어 있어 번역(유료 LLM 호출)을 부르지 않는 페이지.
_EMPTY_PAGE = b'<html><body><div class="title">A. Watermelon</div></body></html>'


class _PageResponse:
    content = _EMPTY_PAGE

    def raise_for_status(self):
        return None


def test_get_codeforces_problem_failed_fetch_retries_on_next_request(minimal_application, monkeypatch):
    outcomes = [requests.ConnectionError("CF 장애"), _PageResponse()]

    def get(url, headers=None, timeout=None):
        outcome = outcomes.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    monkeypatch.setattr(codeforces_problem.requests, "get", get)
    client = minimal_application(problem_codeforces.router)

    first = client.get("/api/problem/codeforces/4A")
    second = client.get("/api/problem/codeforces/4A")

    assert (first.status_code, second.status_code) == (502, 200)


def test_get_codeforces_problem_page_without_statement_is_not_stored(minimal_application, monkeypatch):
    """점검 화면처럼 본문이 없는 200 페이지를 DB 에 남기면 그 문제는 저장 기간 내내 빈 화면이다."""
    fetched = []
    monkeypatch.setattr(
        codeforces_problem.requests, "get", lambda url, **kwargs: fetched.append(url) or _PageResponse()
    )
    client = minimal_application(problem_codeforces.router)

    client.get("/api/problem/codeforces/4A")
    viewer_cache.clear()
    client.get("/api/problem/codeforces/4A")

    assert len(fetched) == 2
