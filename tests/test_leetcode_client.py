"""LeetCode 클라이언트 — GraphQL 응답을 대역으로 두고 스냅샷·본문·목록·제출 파싱을 본다. 네트워크 없음."""

import json

import pytest
import requests

import db
from clients import leetcode
from clients.errors import UpstreamUnavailableError


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"HTTP {self.status_code}")


def _build_question(slug, frontend_id, difficulty, tags, paid=False, category="Algorithms"):
    return {
        "titleSlug": slug,
        "title": slug.replace("-", " ").title(),
        "questionFrontendId": str(frontend_id),
        "difficulty": difficulty,
        "isPaidOnly": paid,
        "categoryTitle": category,
        "stats": json.dumps({"totalAccepted": "24.5M", "totalAcceptedRaw": frontend_id * 10}),
        "topicTags": [{"name": tag, "slug": tag.lower().replace(" ", "-")} for tag in tags],
    }


_QUESTIONS = [
    _build_question("two-sum", 1, "Easy", ["Array", "Hash Table"]),
    _build_question("add-two-numbers", 2, "Medium", ["Linked List", "Math"]),
    _build_question("climbing-stairs", 70, "Easy", ["Dynamic Programming", "Math"]),
    _build_question("edit-distance", 72, "Hard", ["Dynamic Programming", "String"]),
    _build_question("combine-two-tables", 175, "Easy", ["Database"], category="Database"),
    _build_question("consecutive-available-seats", 603, "Easy", ["Database"], paid=True, category="Database"),
]
# questionList 는 한 번에 100개까지 준다 — 둘째 페이지가 생기도록 채운다.
_FILLERS = [_build_question(f"filler-{number}", number, "Medium", ["Filler"]) for number in range(1000, 1100)]
_PROBLEMSET = _QUESTIONS + _FILLERS
_CONTENT = "<p>Given <code>nums</code>, 10<sup>9</sup></p><pre>Input: a\nOutput: b</pre>"


def _build_question_response(query, slug):
    found = next((candidate for candidate in _PROBLEMSET if candidate["titleSlug"] == slug), None)
    if found is None:
        return _Response({"data": {"question": None}})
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
    return _Response({"data": {"question": question}})


def _build_recent_accepted_submissions():
    return [
        {"id": "1", "title": "Two Sum", "titleSlug": "two-sum", "timestamp": "2", "lang": "python3"},
        {"id": "2", "title": "Two Sum", "titleSlug": "two-sum", "timestamp": "1", "lang": "java"},
        {"id": "3", "title": "Add Two Numbers", "titleSlug": "add-two-numbers", "timestamp": "0", "lang": "mysql"},
    ]


def _build_submission_list_response(page):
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
    submissions = rows[page] if page < 2 else []
    return _Response({"data": {"submissionList": {"lastKey": "k", "hasNext": page == 0, "submissions": submissions}}})


def _respond_to_post(url, json=None, headers=None, cookies=None, timeout=None):
    query, variables = json["query"], json["variables"]
    if "questionList(" in query:
        skip, limit = variables["skip"], variables["limit"]
        return _Response(
            {"data": {"questionList": {"totalNum": len(_PROBLEMSET), "data": _PROBLEMSET[skip : skip + limit]}}}
        )
    if "question(titleSlug" in query:
        return _build_question_response(query, variables["slug"])
    if "recentAcSubmissionList" in query:
        return _Response({"data": {"recentAcSubmissionList": _build_recent_accepted_submissions()}})
    if "userStatus" in query:
        signed = bool(cookies) and cookies.get("LEETCODE_SESSION") == "good"
        return _Response({"data": {"userStatus": {"isSignedIn": signed, "username": "me" if signed else ""}}})
    if "submissionList(" in query:
        return _build_submission_list_response(variables["offset"] // 20)
    if "submissionDetails" in query:
        # 제출 코드는 로그인 세션 쿠키가 있어야 읽힌다.
        if cookies != {"LEETCODE_SESSION": "good"}:
            return _Response({"data": {"submissionDetails": None}})
        return _Response({"data": {"submissionDetails": {"code": f"code-{variables['id']}", "lang": {"name": "x"}}}})
    raise AssertionError(f"대역이 모르는 쿼리: {query[:60]}")


@pytest.fixture
def fake_api(monkeypatch):
    """requests.post 대역. 연속 호출 사이 대기는 없앤다."""
    monkeypatch.setattr(leetcode.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(leetcode.requests, "post", _respond_to_post)


def test_get_leetcode_problem_information_number_on_second_page_is_found(fake_api):
    assert leetcode.get_leetcode_problem_information("1099")["problem_reference"] == "filler-1099"


def test_get_leetcode_problem_information_question_list_item_maps_to_problem_metadata(fake_api):
    assert leetcode.get_leetcode_problem_information("175") == {
        "id": 175,
        "platform": "leetcode",
        "problem_reference": "combine-two-tables",
        "title": "Combine Two Tables",
        "tier": 1,
        "tier_name": "LeetCode Easy",
        "tags": ["Database"],
        "url": "https://leetcode.com/problems/combine-two-tables/",
    }


def test_get_leetcode_problem_information_fresh_fetch_stores_snapshot_in_day_cache(fake_api):
    leetcode.get_leetcode_problem_information("two-sum")
    cached = db.get_cache(leetcode.SNAPSHOT_CACHE_KEY, leetcode.SNAPSHOT_TTL_SECONDS)
    assert cached is not None
    assert len(cached) == 106


def test_get_leetcode_problem_information_failed_second_page_caches_nothing(fake_api, monkeypatch):
    problemset_post = leetcode.requests.post

    def _fail_second_page(url, json=None, **kwargs):
        if "questionList(" in json["query"] and json["variables"]["skip"] > 0:
            raise requests.ConnectionError("down")
        return problemset_post(url, json=json, **kwargs)

    monkeypatch.setattr(leetcode.requests, "post", _fail_second_page)
    with pytest.raises(UpstreamUnavailableError):
        leetcode.get_leetcode_problem_information("two-sum")
    assert db.get_stale_cache(leetcode.SNAPSHOT_CACHE_KEY) is None


def test_get_leetcode_problem_statement_html_keeps_pre_lines_and_marks_superscripts(fake_api):
    assert leetcode.get_leetcode_problem_statement("two-sum") == "Given nums, 10^9\n\nInput: a\nOutput: b"


def test_scrape_leetcode_problem_question_response_maps_viewer_and_judge_fields(fake_api):
    assert leetcode.scrape_leetcode_problem("two-sum") == {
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
        "metadata": '{"params":[{},{}]}',
        # 슬러그나 코드가 빈 스텁은 버린다.
        "code_snippets": {"python3": "class Solution:\n    pass", "java": "class Solution {}"},
        "tags": ["Array", "Hash Table"],
        "url": "https://leetcode.com/problems/two-sum/",
    }


def test_list_leetcode_problems_keeps_tag_keys_and_solved_count_without_paid_problems(fake_api):
    problems = leetcode.list_leetcode_problems()

    assert problems[3] == {
        "problem_reference": "edit-distance",
        "problem_id": 72,
        "title": "Edit Distance",
        "level": 3,
        "tags": ["Dynamic Programming", "String"],
        "tag_keys": ["dynamic-programming", "string"],
        "solved_count": 720,
    }
    assert len(problems) == 105  # 106문제 가운데 유료 하나를 뺀다


def test_list_leetcode_problems_null_page_raises_and_caches_nothing(fake_api, monkeypatch):
    problemset_post = leetcode.requests.post

    def _return_null_second_page(url, json=None, **kwargs):
        if "questionList(" in json["query"] and json["variables"]["skip"] > 0:
            return _Response({"data": {"questionList": None}})
        return problemset_post(url, json=json, **kwargs)

    monkeypatch.setattr(leetcode.requests, "post", _return_null_second_page)
    with pytest.raises(UpstreamUnavailableError):
        leetcode.list_leetcode_problems()
    assert db.get_stale_cache(leetcode.SNAPSHOT_CACHE_KEY) is None


def test_get_leetcode_user_submissions_public_list_keeps_latest_submission_per_problem(fake_api):
    assert leetcode.get_leetcode_user_submissions("someone", 20) == [
        {
            "problem_reference": "two-sum",
            "problem_id": 1,
            "title": "Two Sum",
            "tier": 1,
            "tier_name": "LeetCode Easy",
            "tags": ["Array", "Hash Table"],
            "language": "Python 3",
            "code": "",
            "problem_url": "https://leetcode.com/problems/two-sum/",
            "solved_at": "1970-01-01T00:00:02+00:00",
        },
        {
            "problem_reference": "add-two-numbers",
            "problem_id": 2,
            "title": "Add Two Numbers",
            "tier": 2,
            "tier_name": "LeetCode Medium",
            "tags": ["Linked List", "Math"],
            "language": "MySQL",
            "code": "",
            "problem_url": "https://leetcode.com/problems/add-two-numbers/",
            "solved_at": "1970-01-01T00:00:00+00:00",
        },
    ]


def test_get_leetcode_user_submissions_session_reads_accepted_code_across_pages(fake_api):
    assert leetcode.get_leetcode_user_submissions("me", 20, session="good") == [
        {
            "problem_reference": "two-sum",
            "problem_id": 1,
            "title": "Two Sum",
            "tier": 1,
            "tier_name": "LeetCode Easy",
            "tags": ["Array", "Hash Table"],
            "language": "Python 3",
            "code": "code-12",
            "problem_url": "https://leetcode.com/problems/two-sum/",
            "solved_at": "1970-01-01T00:00:02+00:00",
        },
        {
            "problem_reference": "combine-two-tables",
            "problem_id": 175,
            "title": "Combine Two Tables",
            "tier": 1,
            "tier_name": "LeetCode Easy",
            "tags": ["Database"],
            "language": "MySQL",
            "code": "code-13",
            "problem_url": "https://leetcode.com/problems/combine-two-tables/",
            "solved_at": "1970-01-01T00:00:01+00:00",
        },
    ]


def test_get_leetcode_user_submissions_signed_out_session_is_rejected(fake_api):
    with pytest.raises(ValueError):
        leetcode.get_leetcode_user_submissions("me", 5, session="bad")


def test_get_leetcode_user_submissions_session_of_another_account_is_rejected(fake_api):
    with pytest.raises(ValueError):
        leetcode.get_leetcode_user_submissions("other", 5, session="good")


def test_get_leetcode_user_submissions_graphql_errors_raise_instead_of_empty_list(fake_api, monkeypatch):
    problemset_post = leetcode.requests.post

    def _return_submission_list_errors(url, json=None, **kwargs):
        if "submissionList(" in json["query"]:
            return _Response({"errors": [{"message": "rate limited"}]})
        return problemset_post(url, json=json, **kwargs)

    monkeypatch.setattr(leetcode.requests, "post", _return_submission_list_errors)
    with pytest.raises(ValueError):
        leetcode.get_leetcode_user_submissions("me", 20, session="good")
