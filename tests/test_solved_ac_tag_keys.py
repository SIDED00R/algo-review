"""solved.ac 태그 목록(`/tags`) → key·표시 이름 캐시의 규약."""

from unittest.mock import MagicMock, patch

from clients import solved_ac


def _response(items):
    resp = MagicMock()
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"tags": items}
    return resp


def test_a_null_key_does_not_stop_the_rest_of_the_list():
    """`"key": null` 항목이 섞여도 그 항목만 건너뛰고 뒤 항목은 캐시에 들어간다.

    `.get("key","")` 는 명시적 null 에 None 을 돌려준다 — 그대로 담으면 None 키가 캐시에 들어간다.
    """
    items = [
        {"key": "dp", "names": {"ko": "다이나믹 프로그래밍"}},
        {"key": None, "names": {"ko": "깨진 항목"}},
        {"key": "greedy", "names": {"ko": "그리디"}},
    ]
    with patch.object(solved_ac.requests, "get", lambda *a, **k: _response(items)):
        solved_ac._fetch_tag_catalog()
    assert solved_ac._TAG_NAME_BY_KEY == {"dp": "다이나믹 프로그래밍", "greedy": "그리디"}
