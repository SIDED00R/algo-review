"""수집 함수의 실패 문자열과 그 판별자가 함께 움직이는지.

본문 수집 함수(`get_problem_statement`, `get_codeforces_problem_statement`)는 예외 대신 실패 문자열을 돌려준다.
`is_scrape_failure` 가 그것을 가려내지 못하면 그 문자열이 LLM 프롬프트에 들어가고 `problem_statement` 로 영구 저장된다.
"""

from unittest.mock import MagicMock, patch

import requests

import clients as api_client
from clients import codeforces, solved_ac
from routes.problem_resolve import is_scrape_failure


def _build_html_response(body: str) -> MagicMock:
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.status_code = 200
    response.text = body
    response.content = body.encode("utf-8")
    return response


def test_is_scrape_failure_boj_request_failure_returns_true():
    with patch.object(solved_ac.requests, "get", side_effect=requests.ConnectionError("blocked")):
        result = api_client.get_problem_statement(1000)

    assert is_scrape_failure(result), f"판별자가 놓친 실패 문자열: {result!r}"


def test_is_scrape_failure_boj_page_without_sections_returns_true():
    """200 인데 문제 섹션이 없는 경로: 점검 페이지, 리다이렉트."""
    empty_page = _build_html_response("<html><body></body></html>")
    with patch.object(solved_ac.requests, "get", lambda *args, **kwargs: empty_page):
        result = api_client.get_problem_statement(1000)

    assert is_scrape_failure(result), f"판별자가 놓친 실패 문자열: {result!r}"


def test_is_scrape_failure_codeforces_request_failure_returns_true():
    with patch.object(codeforces.requests, "get", side_effect=RuntimeError("blocked")):
        result = api_client.get_codeforces_problem_statement("4A")

    assert is_scrape_failure(result), f"판별자가 놓친 실패 문자열: {result!r}"


def test_is_scrape_failure_real_boj_statement_returns_false():
    """정상 본문을 실패로 보면 본문 없이 리뷰가 나간다."""
    page = (
        '<html><body><div id="problem_description"><p>두 정수를 더하시오.</p></div>'
        '<div id="problem_input"><p>첫 줄에 A 와 B.</p></div></body></html>'
    )
    with patch.object(solved_ac.requests, "get", lambda *args, **kwargs: _build_html_response(page)):
        result = api_client.get_problem_statement(1000)

    assert not is_scrape_failure(result), f"정상 본문을 실패로 봤다: {result[:60]!r}"


def test_is_scrape_failure_blank_text_returns_true():
    assert is_scrape_failure("   ")
