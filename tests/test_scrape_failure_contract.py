"""수집 함수의 실패 문자열이 문제 본문으로 쓰이지 않는지.

`resolve_statement` 가 수집 함수의 실패 문자열을 가려내지 못하면 그 문자열이 LLM 프롬프트의 문제 설명 자리에 들어간다.
"""

from unittest.mock import MagicMock, patch

import requests

from clients import boj_problem, codeforces_problem
from routes.problem_resolve import resolve_statement


def _build_html_response(body: str) -> MagicMock:
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.status_code = 200
    response.text = body
    response.content = body.encode("utf-8")
    return response


def test_resolve_statement_boj_request_failure_returns_empty():
    with patch.object(boj_problem.requests, "get", side_effect=requests.ConnectionError("blocked")):
        assert resolve_statement("boj", {"problem_reference": "1000"}) == ""


def test_resolve_statement_boj_page_without_sections_returns_empty():
    """200 인데 문제 섹션이 없는 경로: 점검 페이지, 리다이렉트."""
    empty_page = _build_html_response("<html><body></body></html>")
    with patch.object(boj_problem.requests, "get", lambda *args, **kwargs: empty_page):
        assert resolve_statement("boj", {"problem_reference": "1000"}) == ""


def test_resolve_statement_codeforces_request_failure_returns_empty():
    with patch.object(codeforces_problem.requests, "get", side_effect=RuntimeError("blocked")):
        assert resolve_statement("codeforces", {"problem_reference": "4A"}) == ""


def test_resolve_statement_real_boj_statement_returns_it():
    """정상 본문을 실패로 보면 본문 없이 리뷰가 나간다."""
    page = (
        '<html><body><div id="problem_description"><p>두 정수를 더하시오.</p></div>'
        '<div id="problem_input"><p>첫 줄에 A 와 B.</p></div></body></html>'
    )
    with patch.object(boj_problem.requests, "get", lambda *args, **kwargs: _build_html_response(page)):
        statement = resolve_statement("boj", {"problem_reference": "1000"})

    assert "두 정수를 더하시오." in statement
