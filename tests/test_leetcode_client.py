"""LeetCode 클라이언트 — GraphQL·REST 응답을 대역으로 두고 스냅샷·본문·검색·제출 파싱을 본다. 네트워크 없음."""

import pytest
import requests

import db
from clients import leetcode as lc
from clients.utils import UpstreamUnavailable


class _Resp:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def _q(slug, fid, difficulty, tags, paid=False, category="Algorithms"):
    return {
        "titleSlug": slug,
        "title": slug.replace("-", " ").title(),
        "questionFrontendId": str(fid),
        "difficulty": difficulty,
        "isPaidOnly": paid,
        "categoryTitle": category,
        "topicTags": [{"name": t, "slug": t.lower().replace(" ", "-")} for t in tags],
    }


_QUESTIONS = [
    _q("two-sum", 1, "Easy", ["Array", "Hash Table"]),
    _q("add-two-numbers", 2, "Medium", ["Linked List", "Math"]),
    _q("climbing-stairs", 70, "Easy", ["Dynamic Programming", "Math"]),
    _q("edit-distance", 72, "Hard", ["Dynamic Programming", "String"]),
    _q("combine-two-tables", 175, "Easy", ["Database"], category="Database"),
    _q("consecutive-available-seats", 603, "Easy", ["Database"], paid=True, category="Database"),
]
# questionList 는 한 번에 100개까지 준다 — 둘째 페이지가 생기도록 채운다.
_FILLERS = [_q(f"filler-{number}", number, "Medium", ["Filler"]) for number in range(1000, 1100)]
_PROBLEMSET = _QUESTIONS + _FILLERS
# 목록 순서와 인기순이 달라야 정렬이 보인다(edit-distance 가 climbing-stairs 보다 뒤에 있지만 더 많이 풀렸다).
_ACS = {
    "two-sum": 100,
    "add-two-numbers": 50,
    "climbing-stairs": 80,
    "edit-distance": 90,
    "combine-two-tables": 60,
    "consecutive-available-seats": 5,
}
_CONTENT = "<p>Given <code>nums</code>, 10<sup>9</sup></p><pre>Input: a\nOutput: b</pre>"


@pytest.fixture
def fake_api(monkeypatch):
    """requests.post/get 대역. 연속 호출 사이 대기는 없앤다."""
    monkeypatch.setattr(lc.time, "sleep", lambda seconds: None)

    def _post(url, json=None, headers=None, cookies=None, timeout=None):
        query, variables = json["query"], json["variables"]
        if "questionList(" in query:
            skip, limit = variables["skip"], variables["limit"]
            return _Resp(
                {"data": {"questionList": {"totalNum": len(_PROBLEMSET), "data": _PROBLEMSET[skip : skip + limit]}}}
            )
        if "question(titleSlug" in query:
            found = next((q for q in _PROBLEMSET if q["titleSlug"] == variables["slug"]), None)
            if found is None:
                return _Resp({"data": {"question": None}})
            question = {
                **found,
                "questionId": str(int(found["questionFrontendId"]) + 1000),
                "content": None if found["isPaidOnly"] else _CONTENT,
                "exampleTestcases": "[2,7]\n9",
                "metaData": '{"params":[{},{}]}',
            }
            # 쿼리가 실제로 요청할 때만 싣는다 — 쿼리에서 필드가 빠지면 테스트가 빨개져야 한다.
            if "codeSnippets{langSlug code}" in query:
                question["codeSnippets"] = [
                    {"langSlug": "python3", "code": "class Solution:\n    pass"},
                    {"langSlug": "java", "code": "class Solution {}"},
                    {"langSlug": "", "code": "x"},
                    {"langSlug": "rust", "code": ""},
                ]
            return _Resp({"data": {"question": question}})
        if "recentAcSubmissionList" in query:
            return _Resp(
                {
                    "data": {
                        "recentAcSubmissionList": [
                            {
                                "id": "1",
                                "title": "Two Sum",
                                "titleSlug": "two-sum",
                                "timestamp": "2",
                                "lang": "python3",
                            },
                            {
                                "id": "2",
                                "title": "Two Sum",
                                "titleSlug": "two-sum",
                                "timestamp": "1",
                                "lang": "java",
                            },
                            {
                                "id": "3",
                                "title": "Add Two Numbers",
                                "titleSlug": "add-two-numbers",
                                "timestamp": "0",
                                "lang": "mysql",
                            },
                        ]
                    }
                }
            )
        if "userStatus" in query:
            signed = bool(cookies) and cookies.get("LEETCODE_SESSION") == "good"
            return _Resp({"data": {"userStatus": {"isSignedIn": signed, "username": "me" if signed else ""}}})
        if "submissionList(" in query:
            page = variables["offset"] // 20
            rows = [
                [
                    {
                        "id": "11",
                        "statusDisplay": "Wrong Answer",
                        "lang": "python3",
                        "timestamp": "3",
                        "title": "Two Sum",
                        "titleSlug": "two-sum",
                    },
                    {
                        "id": "12",
                        "statusDisplay": "Accepted",
                        "lang": "python3",
                        "timestamp": "2",
                        "title": "Two Sum",
                        "titleSlug": "two-sum",
                    },
                ],
                [
                    {
                        "id": "13",
                        "statusDisplay": "Accepted",
                        "lang": "mysql",
                        "timestamp": "1",
                        "title": "Combine Two Tables",
                        "titleSlug": "combine-two-tables",
                    }
                ],
            ]
            return _Resp(
                {
                    "data": {
                        "submissionList": {
                            "lastKey": "k",
                            "hasNext": page == 0,
                            "submissions": rows[page] if page < 2 else [],
                        }
                    }
                }
            )
        if "submissionDetails" in query:
            # 제출 코드는 로그인 세션 쿠키가 있어야 읽힌다.
            if cookies != {"LEETCODE_SESSION": "good"}:
                return _Resp({"data": {"submissionDetails": None}})
            return _Resp({"data": {"submissionDetails": {"code": f"code-{variables['id']}", "lang": {"name": "x"}}}})
        raise AssertionError(f"대역이 모르는 쿼리: {query[:60]}")

    def _get(url, headers=None, timeout=None):
        return _Resp(
            {
                "stat_status_pairs": [
                    {"stat": {"question__title_slug": slug, "total_acs": n}} for slug, n in _ACS.items()
                ]
            }
        )

    monkeypatch.setattr(lc.requests, "post", _post)
    monkeypatch.setattr(lc.requests, "get", _get)


def test_get_leetcode_problem_info_number_on_second_page_is_found(fake_api):
    assert lc.get_leetcode_problem_info("1099")["problem_ref"] == "filler-1099"


def test_get_leetcode_problem_info_question_list_item_maps_to_problem_meta(fake_api):
    assert lc.get_leetcode_problem_info("175") == {
        "id": 175,
        "platform": "leetcode",
        "problem_ref": "combine-two-tables",
        "title": "Combine Two Tables",
        "tier": 1,
        "tier_name": "LeetCode Easy",
        "tags": ["Database"],
        "url": "https://leetcode.com/problems/combine-two-tables/",
    }


def test_get_leetcode_problem_info_fresh_fetch_stores_snapshot_in_day_cache(fake_api):
    lc.get_leetcode_problem_info("two-sum")
    cached = db.cache_get(lc.SNAPSHOT_CACHE_KEY, lc.SNAPSHOT_TTL_SEC)
    assert cached is not None
    assert len(cached) == 106


def test_get_leetcode_problem_info_failed_second_page_caches_nothing(fake_api, monkeypatch):
    problemset_post = lc.requests.post

    def _second_page_down(url, json=None, **kwargs):
        if "questionList(" in json["query"] and json["variables"]["skip"] > 0:
            raise requests.ConnectionError("down")
        return problemset_post(url, json=json, **kwargs)

    monkeypatch.setattr(lc.requests, "post", _second_page_down)
    with pytest.raises(UpstreamUnavailable):
        lc.get_leetcode_problem_info("two-sum")
    assert db.cache_get_stale(lc.SNAPSHOT_CACHE_KEY) is None


def test_get_leetcode_problem_statement_html_keeps_pre_lines_and_marks_superscripts(fake_api):
    assert lc.get_leetcode_problem_statement("two-sum") == "Given nums, 10^9\n\nInput: a\nOutput: b"


def test_scrape_lc_problem_question_response_maps_viewer_and_judge_fields(fake_api):
    assert lc.scrape_lc_problem("two-sum") == {
        "title": "Two Sum",
        "problem_id": 1,
        # 채점기 호출용 내부 번호는 문제 번호와 다르고 문자열이다.
        "question_id": "1001",
        "difficulty": "Easy",
        "tier": 1,
        "category": "Algorithms",
        "is_paid_only": False,
        "content_html": _CONTENT,
        "example_testcases": "[2,7]\n9",
        "meta_data": '{"params":[{},{}]}',
        # 슬러그나 코드가 빈 스텁은 버린다.
        "code_snippets": {"python3": "class Solution:\n    pass", "java": "class Solution {}"},
        "tags": ["Array", "Hash Table"],
        "url": "https://leetcode.com/problems/two-sum/",
    }


def test_search_lc_problems_by_tag_name_sorts_by_popularity(fake_api):
    assert lc.search_lc_problems_by_tag("Dynamic Programming", 1, 3, set()) == [
        {
            "id": "edit-distance",
            "problem_id": 72,
            "title": "Edit Distance",
            "tier": 3,
            "tier_name": "Hard",
            "url": "https://leetcode.com/problems/edit-distance/",
        },
        {
            "id": "climbing-stairs",
            "problem_id": 70,
            "title": "Climbing Stairs",
            "tier": 1,
            "tier_name": "Easy",
            "url": "https://leetcode.com/problems/climbing-stairs/",
        },
    ]


def test_search_lc_problems_by_tag_paid_problem_is_excluded(fake_api):
    assert lc.search_lc_problems_by_tag("database", 1, 3, set()) == [
        {
            "id": "combine-two-tables",
            "problem_id": 175,
            "title": "Combine Two Tables",
            "tier": 1,
            "tier_name": "Easy",
            "url": "https://leetcode.com/problems/combine-two-tables/",
        }
    ]


def test_search_lc_problems_by_tag_solved_problem_is_excluded(fake_api):
    assert lc.search_lc_problems_by_tag("dynamic-programming", 3, 3, {"edit-distance"}) == []


def test_get_leetcode_user_submissions_public_list_keeps_latest_submission_per_problem(fake_api):
    assert lc.get_leetcode_user_submissions("someone", 20) == [
        {
            "problem_ref": "two-sum",
            "problem_id": 1,
            "title": "Two Sum",
            "tier": 1,
            "tier_name": "LeetCode Easy",
            "tags": ["Array", "Hash Table"],
            "language": "Python 3",
            "code": "",
            "problem_url": "https://leetcode.com/problems/two-sum/",
        },
        {
            "problem_ref": "add-two-numbers",
            "problem_id": 2,
            "title": "Add Two Numbers",
            "tier": 2,
            "tier_name": "LeetCode Medium",
            "tags": ["Linked List", "Math"],
            "language": "MySQL",
            "code": "",
            "problem_url": "https://leetcode.com/problems/add-two-numbers/",
        },
    ]


def test_get_leetcode_user_submissions_session_reads_accepted_code_across_pages(fake_api):
    assert lc.get_leetcode_user_submissions("me", 20, session="good") == [
        {
            "problem_ref": "two-sum",
            "problem_id": 1,
            "title": "Two Sum",
            "tier": 1,
            "tier_name": "LeetCode Easy",
            "tags": ["Array", "Hash Table"],
            "language": "Python 3",
            "code": "code-12",
            "problem_url": "https://leetcode.com/problems/two-sum/",
        },
        {
            "problem_ref": "combine-two-tables",
            "problem_id": 175,
            "title": "Combine Two Tables",
            "tier": 1,
            "tier_name": "LeetCode Easy",
            "tags": ["Database"],
            "language": "MySQL",
            "code": "code-13",
            "problem_url": "https://leetcode.com/problems/combine-two-tables/",
        },
    ]


def test_get_leetcode_user_submissions_signed_out_session_is_rejected(fake_api):
    with pytest.raises(ValueError):
        lc.get_leetcode_user_submissions("me", 5, session="bad")


def test_get_leetcode_user_submissions_session_of_another_account_is_rejected(fake_api):
    with pytest.raises(ValueError):
        lc.get_leetcode_user_submissions("other", 5, session="good")


def test_get_leetcode_user_submissions_graphql_errors_raise_instead_of_empty_list(fake_api, monkeypatch):
    problemset_post = lc.requests.post

    def _submission_list_errors(url, json=None, **kwargs):
        if "submissionList(" in json["query"]:
            return _Resp({"errors": [{"message": "rate limited"}]})
        return problemset_post(url, json=json, **kwargs)

    monkeypatch.setattr(lc.requests, "post", _submission_list_errors)
    with pytest.raises(ValueError):
        lc.get_leetcode_user_submissions("me", 20, session="good")
