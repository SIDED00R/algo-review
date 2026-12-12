"""solved.ac 태그 검색 실패가 빈 결과로 바뀌지 않는지.

검색기가 전면 실패를 빈 목록으로 돌려주면 호출부가 "조건에 맞는 문제 없음"과 구분할 수 없다.
"""

import pytest
import requests

from clients import ProblemSearchError, solved_ac


class _Blocked:
    """solved.ac 가 Cloud Run 을 막을 때의 응답(403)."""

    status_code = 403
    ok = False

    def raise_for_status(self):
        raise requests.HTTPError("403 Client Error: Forbidden")

    def json(self):
        return {}


def test_search_problems_by_tag_forbidden_response_raises_search_error(monkeypatch):
    monkeypatch.setattr(solved_ac.requests, "get", lambda *args, **kwargs: _Blocked())

    with pytest.raises(ProblemSearchError):
        solved_ac.search_problems_by_tag("math", 1, 5, exclude_ids=set())
