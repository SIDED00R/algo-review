"""/api/problem/codeforces 는 실패한 수집을 진행 중 작업 맵에도 DB 저장본에도 남기지 않는다.

실패한 작업이 맵에 남으면 같은 문제의 다음 요청이 그 실패를 다시 받아 그 문제가 영구 실패로 굳는다.
"""

import requests

from clients import codeforces_problem
from llm import claude_client
from routes import problem_codeforces
from routes.problem_cache import viewer_cache

# 본문 섹션이 비어 있어 번역(유료 LLM 호출)을 부르지 않는 페이지.
_EMPTY_PAGE = b'<html><body><div class="title">A. Watermelon</div></body></html>'
_STATEMENT_PAGE = (
    b'<html><body><div id="pageContent"><div></div><div></div><div><div></div><div><div class="problem-statement">'
    b'<div class="title">A. Watermelon</div><div>Print YES.</div></div></div></div></div></body></html>'
)


class _PageResponse:
    status_code = 200
    url = "https://codeforces.com/contest/4/problem/A"

    def __init__(self, content: bytes):
        self.content = content

    def raise_for_status(self):
        return None


def test_get_codeforces_problem_failed_fetch_retries_on_next_request(minimal_application, monkeypatch):
    outcomes = [requests.ConnectionError("CF 장애"), _PageResponse(_EMPTY_PAGE)]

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
    pages = [_PageResponse(_EMPTY_PAGE), _PageResponse(_STATEMENT_PAGE)]
    monkeypatch.setattr(codeforces_problem.requests, "get", lambda url, **kwargs: pages.pop(0))
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", lambda system_prompt, user_prompt: "YES 를 출력하시오.")
    client = minimal_application(problem_codeforces.router)

    client.get("/api/problem/codeforces/4A")
    viewer_cache.clear()
    second = client.get("/api/problem/codeforces/4A")

    assert second.json()["statement_sections_ko"]["statement"] == "YES 를 출력하시오."
