"""solved.ac 태그 목록(`/tags`)에서 태그 이름을 붙이는 규약."""

from unittest.mock import MagicMock

from clients import solved_ac

_CATALOG = {
    "tags": [
        {"key": "dp", "names": {"ko": "다이나믹 프로그래밍"}},
        {"key": None, "names": {"ko": "깨진 항목"}},
        {"key": "greedy", "names": {"ko": "그리디"}},
    ]
}
_PROBLEM = {
    "problemId": 1000,
    "level": 1,
    "titles": [{"language": "ko", "title": "A+B", "isOriginal": True}],
    "judgeIds": [{"ojId": "boj", "problemId": "1000"}],
    "tags": [{"key": "greedy"}],
}


def _fake_get(url, **kwargs):
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = _CATALOG if url.endswith("/tags") else _PROBLEM
    return response


def test_get_problem_information_null_key_in_tag_catalog_still_names_later_tags(monkeypatch):
    """`"key": null` 항목은 그 항목만 건너뛴다. 목록 순회가 멈추면 뒤 태그가 key 로 저장된다."""
    monkeypatch.setattr(solved_ac.requests, "get", _fake_get)

    assert solved_ac.get_problem_information(1000)["tags"] == ["그리디"]
