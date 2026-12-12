"""solved.ac v4 응답 → 앱 메타 변환 규약.

v3(2026-11-30 종료, 410)와 달라진 점을 고정한다:
  - 모든 요청에 앱 자격증명 헤더가 있어야 한다(없으면 403).
  - 제목은 `titles[]`, 문제의 태그는 key 만 온다 — 이름은 `/tags` 에서 붙인다.
  - 묶음 조회가 없어 검색으로 묻는데, 사용자 토큰 없는 검색은 8항까지다(넘으면 401).
  - 다른 OJ(정올 등) 문제가 섞여 나오므로 추천 검색은 `oj:boj` 로 거른다.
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


def _problem(pid, level=1, titles=None, tags=("math",), judges=("boj",)):
    if titles is None:
        titles = [
            {"language": "en", "title": "A+B", "isOriginal": True},
            {"language": "ko", "title": "에이 더하기 비", "isOriginal": False},
        ]
    return {
        "problemId": pid,
        "level": level,
        "titles": titles,
        "judgeIds": [{"ojId": oj, "problemId": str(pid), "subId": "", "solverCount": None} for oj in judges],
        "tags": [{"key": key, "isMeta": False} for key in tags],
    }


class _Resp:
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
    """URL 로 응답을 고르는 requests.get 대역. 호출 기록과 실패 주입 스위치를 돌려준다."""
    state = {"calls": [], "tags_status": 200, "failing_ids": set()}

    def get(url, params=None, headers=None, timeout=None):
        params = params or {}
        state["calls"].append({"url": url, "params": params, "headers": headers or {}})
        if url.endswith("/tags"):
            return _Resp(_TAGS, state["tags_status"])
        if url.endswith("/problems"):
            ids = [int(term.removeprefix("id:")) for term in params["q"].split("|") if term.startswith("id:")]
            if state["failing_ids"] & set(ids):
                return _Resp({}, 500)
            return _Resp({"problems": [_problem(pid) for pid in ids]})
        pid = int(url.rsplit("/", 1)[1])
        return _Resp(_problem(pid))

    monkeypatch.setattr(solved_ac.requests, "get", get)
    monkeypatch.setattr(solved_ac.settings, "solved_ac_client_id", "test-client-id")
    monkeypatch.setattr(solved_ac.settings, "solved_ac_client_secret", "test-client-secret")
    return state


def test_every_request_carries_the_app_credentials(fake_api):
    solved_ac.get_problem_info(1000)
    solved_ac.get_problems_bulk([1000])
    solved_ac.search_problems_by_tag("math", 1, 5, exclude_ids=set())

    assert fake_api["calls"], "요청이 나가지 않았다"
    for call in fake_api["calls"]:
        assert call["headers"].get("x-client-id") == "test-client-id", call["url"]
        assert call["headers"].get("x-client-secret") == "test-client-secret", call["url"]


def test_problem_info_uses_the_korean_title_and_korean_tag_names(fake_api):
    info = solved_ac.get_problem_info(1000)

    assert fake_api["calls"][0]["url"].endswith("/api/v4/problems/1000")
    assert info == {
        "id": 1000,
        "title": "에이 더하기 비",
        "tier": 1,
        "tier_name": solved_ac.TIER_NAMES[1],
        "tags": ["수학"],
    }


def test_the_boj_title_wins_over_another_judges_korean_title():
    """2884 실측 순서: 백준 영어 원문 → 정올 한국어 원문 → 백준 한국어 번역. 백준 제목은 `알람 시계`."""
    data = _problem(
        2884,
        judges=("boj", "jungol"),
        titles=[
            {"ojId": "boj", "language": "en", "title": "SPAVANAC", "isOriginal": True},
            {"ojId": "jungol", "language": "ko", "title": "시계", "isOriginal": True},
            {"ojId": "boj", "language": "ko", "title": "알람 시계", "isOriginal": False},
        ],
    )
    assert solved_ac._title(data, 2884) == "알람 시계"


def test_a_number_only_on_another_judge_is_not_a_boj_problem(fake_api, monkeypatch):
    """v4 는 정올·doj 문제(번호 100022~)도 200 으로 준다 — 백준 문제로 받으면 그 메타가 리뷰에 저장된다."""
    monkeypatch.setattr(
        solved_ac.requests,
        "get",
        lambda url, **k: _Resp(_TAGS) if url.endswith("/tags") else _Resp(_problem(101001, judges=("doj",))),
    )

    with pytest.raises(solved_ac.ProblemNotFound):
        solved_ac.get_problem_info(101001)


def test_title_falls_back_to_the_original_when_there_is_no_korean_one():
    data = _problem(
        1000,
        titles=[
            {"language": "ja", "title": "訳", "isOriginal": False},
            {"language": "en", "title": "Original", "isOriginal": True},
        ],
    )
    assert solved_ac._title(data, 1000) == "Original"
    assert solved_ac._title({"titles": []}, 1000) == "문제 1000"


def test_a_tag_missing_from_the_public_list_keeps_its_key(fake_api, monkeypatch):
    monkeypatch.setattr(
        solved_ac.requests,
        "get",
        lambda url, **k: _Resp(_TAGS) if url.endswith("/tags") else _Resp(_problem(1000, tags=("math", "hidden_tag"))),
    )

    assert solved_ac.get_problem_info(1000)["tags"] == ["수학", "hidden_tag"]


def test_tag_list_failure_fails_the_lookup_instead_of_storing_keys(fake_api):
    """key(`math`)를 이름 대신 돌려주면 같은 태그가 DB 에서 `math`·`수학` 으로 갈라진다."""
    fake_api["tags_status"] = 503

    with pytest.raises(requests.HTTPError):
        solved_ac.get_problem_info(1000)


def test_the_tag_catalog_is_applied_only_after_the_whole_list_is_read(fake_api, monkeypatch):
    """한 항목씩 채우면 채우는 도중 다른 스레드가 비지 않은 캐시를 보고 조회를 건너뛴다.

    순회가 중간에 멈추면(여기선 깨진 항목의 예외) 캐시에 아무것도 남지 않아야 다 읽은 뒤 반영한 것이다."""
    broken = {"tags": [{"key": "math", "names": {"ko": "수학"}}, {"key": "impl", "names": "깨진 값"}]}
    monkeypatch.setattr(solved_ac.requests, "get", lambda url, **k: _Resp(broken))

    with pytest.raises(AttributeError):
        solved_ac._fetch_tag_catalog()
    assert solved_ac._TAG_NAME_BY_KEY == {}


def test_the_tag_list_is_fetched_once_and_reused(fake_api):
    solved_ac.get_problem_info(1000)
    solved_ac.get_problem_info(1001)

    assert sum(call["url"].endswith("/tags") for call in fake_api["calls"]) == 1


def test_bulk_lookup_asks_at_most_eight_ids_per_search(fake_api):
    ids = list(range(1000, 1019))  # 19개 → 8 + 8 + 3

    result = solved_ac.get_problems_bulk(ids)

    searches = [call["params"]["q"] for call in fake_api["calls"] if call["url"].endswith("/problems")]
    assert [len(q.split("|")) for q in searches] == [8, 8, 3]
    assert searches[0] == "|".join(f"id:{pid}" for pid in range(1000, 1008))
    assert sorted(result) == ids
    assert result[1000]["title"] == "에이 더하기 비" and result[1000]["tags"] == ["수학"]


def test_a_tag_list_failure_skips_the_bulk_batch_instead_of_raising(fake_api):
    """import 라우트(routes/import_github.py)는 get_problems_bulk 를 try 없이 부른다 — 예외가 새면 import 전체가 500 이다."""
    fake_api["tags_status"] = 503

    assert solved_ac.get_problems_bulk(list(range(1000, 1010))) == {}


def test_a_failed_bulk_batch_is_skipped_without_losing_the_others(fake_api):
    fake_api["failing_ids"] = {1009}
    ids = list(range(1000, 1019))

    result = solved_ac.get_problems_bulk(ids)

    assert sorted(result) == list(range(1000, 1008)) + list(range(1016, 1019))


def test_tag_search_asks_only_for_boj_problems(fake_api, monkeypatch):
    seen = {}

    def get(url, params=None, **k):
        seen.update(url=url, params=params)
        return _Resp({"problems": [_problem(1541, level=9), _problem(1000, level=9)]})

    monkeypatch.setattr(solved_ac.requests, "get", get)

    found = solved_ac.search_problems_by_tag("math", 9, 13, exclude_ids={1000})

    assert seen["url"].endswith("/api/v4/problems")
    assert seen["params"]["q"] == "tag:math tier:s2..g3 solved:1000.. oj:boj"
    assert seen["params"]["sort"] == "solved" and seen["params"]["direction"] == "desc"
    assert found == [{"id": 1541, "title": "에이 더하기 비", "tier": 9, "tier_name": solved_ac.TIER_NAMES[9]}]


def test_tag_search_uses_the_given_solved_floor(fake_api):
    """높은 티어 그룹은 풀이자 하한을 낮춰 검색한다(problem_pool.BOJ_GROUPS) — 하한이 쿼리에 실려야 한다."""
    solved_ac.search_problems_by_tag("math", 16, 20, exclude_ids=set(), min_solved=200)

    assert fake_api["calls"][-1]["params"]["q"] == "tag:math tier:p5..p1 solved:200.. oj:boj"
