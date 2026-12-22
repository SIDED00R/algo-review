"""solved.ac v4 응답을 앱 메타로 바꾸는 규약.

- 모든 요청에 앱 자격증명 헤더가 있어야 한다(없으면 403).
- 제목은 `titles[]` 에서 고르고, 문제의 태그는 key 만 와서 이름은 `/tags` 에서 붙인다.
- 사용자 토큰 없는 검색은 8항까지다(넘으면 401).
- 다른 OJ(정올 등) 문제가 섞여 오므로 백준 문제만 받는다.
"""

import pytest
import requests

from clients import solved_ac

_TAGS = {
    "tags": [
        {"key": "math", "names": {"ko": "수학", "en": "mathematics"}},
        {"key": "impl", "names": {"ko": "구현", "en": "implementation"}},
    ]
}


def _build_problem(problem_id, level=1, titles=None, tags=("math",), judges=("boj",)):
    if titles is None:
        titles = [
            {"language": "en", "title": "A+B", "isOriginal": True},
            {"language": "ko", "title": "에이 더하기 비", "isOriginal": False},
        ]
    return {
        "problemId": problem_id,
        "level": level,
        "titles": titles,
        "judgeIds": [
            {"ojId": judge, "problemId": str(problem_id), "subId": "", "solverCount": None} for judge in judges
        ],
        "tags": [{"key": key, "isMeta": False} for key in tags],
    }


class _Response:
    def __init__(self, payload, status=200):
        self.payload = payload
        self.status_code = status

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} Client Error", response=self)

    def json(self):
        return self.payload


@pytest.fixture
def fake_api(monkeypatch):
    """URL 로 응답을 고르는 requests.get 대역. 호출 기록과 응답 교체 스위치를 돌려준다."""
    state = {
        "calls": [],
        "searches": [],
        "tags_payload": _TAGS,
        "tags_status": 200,
        "problems": {},
        "search_result": None,
    }

    def get(url, params=None, headers=None, timeout=None):
        state["calls"].append({"url": url, "params": params or {}, "headers": headers or {}})
        if url.endswith("/tags"):
            return _Response(state["tags_payload"], state["tags_status"])
        if url.endswith("/problems"):
            state["searches"].append(params["q"])
            if state["search_result"] is not None:
                return _Response({"problems": state["search_result"]})
            ids = [int(term.removeprefix("id:")) for term in params["q"].split("|") if term.startswith("id:")]
            return _Response({"problems": [_build_problem(problem_id) for problem_id in ids]})
        problem_id = int(url.rsplit("/", 1)[1])
        return _Response(state["problems"].get(problem_id) or _build_problem(problem_id))

    monkeypatch.setattr(solved_ac.requests, "get", get)
    monkeypatch.setattr(solved_ac.settings, "solved_ac_client_id", "test-client-id")
    monkeypatch.setattr(solved_ac.settings, "solved_ac_client_secret", "test-client-secret")
    return state


@pytest.mark.parametrize(
    "request_problems",
    [
        pytest.param(lambda: solved_ac.get_problem_information(1000), id="problem_information"),
        pytest.param(lambda: solved_ac.get_problems_bulk([1000]), id="bulk"),
        pytest.param(lambda: solved_ac.list_boj_problems_after(999), id="problem_list"),
    ],
)
def test_solved_ac_request_any_endpoint_sends_application_credentials(fake_api, request_problems):
    request_problems()

    headers = fake_api["calls"][0]["headers"]
    assert (headers["x-client-id"], headers["x-client-secret"]) == ("test-client-id", "test-client-secret")


def test_get_problem_information_v4_response_returns_korean_title_and_tag_names(fake_api):
    assert solved_ac.get_problem_information(1000) == {
        "id": 1000,
        "title": "에이 더하기 비",
        "tier": 1,
        "tier_name": "Bronze V",
        "tags": ["수학"],
    }


def test_get_problem_information_other_judge_korean_title_returns_boj_title(fake_api):
    """2884 실측 순서: 백준 영어 원문 → 정올 한국어 원문 → 백준 한국어 번역. 백준 제목은 `알람 시계`."""
    fake_api["problems"][2884] = _build_problem(
        2884,
        judges=("boj", "jungol"),
        titles=[
            {"ojId": "boj", "language": "en", "title": "SPAVANAC", "isOriginal": True},
            {"ojId": "jungol", "language": "ko", "title": "시계", "isOriginal": True},
            {"ojId": "boj", "language": "ko", "title": "알람 시계", "isOriginal": False},
        ],
    )

    assert solved_ac.get_problem_information(2884)["title"] == "알람 시계"


def test_get_problem_information_number_only_on_other_judge_raises_not_found(fake_api):
    """v4 는 정올·doj 문제(번호 100022~)도 200 으로 준다. 받으면 그 메타가 백준 문제로 리뷰에 저장된다."""
    fake_api["problems"][101001] = _build_problem(101001, judges=("doj",))

    with pytest.raises(solved_ac.ProblemNotFoundError):
        solved_ac.get_problem_information(101001)


def test_get_problem_information_no_korean_title_returns_original_title(fake_api):
    fake_api["problems"][1000] = _build_problem(
        1000,
        titles=[
            {"language": "ja", "title": "訳", "isOriginal": False},
            {"language": "en", "title": "Original", "isOriginal": True},
        ],
    )

    assert solved_ac.get_problem_information(1000)["title"] == "Original"


def test_get_problem_information_no_titles_returns_placeholder_title(fake_api):
    fake_api["problems"][1000] = _build_problem(1000, titles=[])

    assert solved_ac.get_problem_information(1000)["title"] == "문제 1000"


def test_get_problem_information_tag_missing_from_catalog_returns_key(fake_api):
    fake_api["problems"][1000] = _build_problem(1000, tags=("math", "hidden_tag"))

    assert solved_ac.get_problem_information(1000)["tags"] == ["수학", "hidden_tag"]


def test_get_problem_information_tag_catalog_failure_raises(fake_api):
    """key(`math`)를 이름 대신 돌려주면 같은 태그가 DB 에서 `math`·`수학` 으로 갈라진다."""
    fake_api["tags_status"] = 503

    with pytest.raises(requests.HTTPError):
        solved_ac.get_problem_information(1000)


def test_get_problem_information_catalog_broken_midway_fetches_whole_catalog_next_time(fake_api):
    """태그 캐시는 목록을 다 읽은 뒤 한 번에 반영한다.

    한 항목씩 채우면 순회가 중간에 멈췄을 때 캐시가 비지 않은 채 남아, 다음 조회가 목록을 다시 받지 않고
    아직 안 들어간 태그를 key 로 돌려준다.
    """
    fake_api["tags_payload"] = {"tags": [{"key": "math", "names": {"ko": "수학"}}, {"key": "impl", "names": "깨진 값"}]}
    with pytest.raises(AttributeError):
        solved_ac.get_problem_information(1000)

    fake_api["tags_payload"] = _TAGS
    fake_api["problems"][1001] = _build_problem(1001, tags=("math", "impl"))

    assert solved_ac.get_problem_information(1001)["tags"] == ["수학", "구현"]


def test_get_problems_bulk_nine_ids_searches_eight_then_one(fake_api):
    result = solved_ac.get_problems_bulk([1000, 1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008])

    assert fake_api["searches"] == [
        "id:1000|id:1001|id:1002|id:1003|id:1004|id:1005|id:1006|id:1007",
        "id:1008",
    ]
    assert list(result) == [1000, 1001, 1002, 1003, 1004, 1005, 1006, 1007, 1008]


def test_list_boj_problems_after_queries_boj_only_and_keeps_tag_names_and_keys(fake_api):
    """v4 는 다른 OJ 문제도 돌려준다. `oj:boj` 가 빠지면 백준에 없는 번호가 문제 목록에 섞인다."""
    fake_api["search_result"] = [{**_build_problem(1541, level=9, tags=("math", "impl")), "solvedUserCount": 77}]

    found = solved_ac.list_boj_problems_after(1540)

    assert fake_api["searches"] == ["oj:boj id:1541.."]
    assert found == [
        {
            "problem_reference": "1541",
            "problem_id": 1541,
            "title": "에이 더하기 비",
            "level": 9,
            "tags": ["수학", "구현"],
            "tag_keys": ["math", "impl"],
            "solved_count": 77,
        }
    ]
