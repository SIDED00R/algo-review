"""clients/leetcode_judge — requests.Session 대역으로 예제 분할·결과 정규화·자격증명 순서·쿠키 갱신 저장을 본다. 네트워크 없음."""

import json

import pytest
from requests.cookies import RequestsCookieJar

import db
from clients import leetcode_judge as judge

_TWO_PARAMETERS_METADATA = json.dumps({"params": [{"name": "nums"}, {"name": "target"}]})


class _Response:
    def __init__(self, payload, status=200):
        self._payload = payload
        self.status_code = status
        self.headers = {"Content-Type": "application/json"}
        self.cookies = RequestsCookieJar()

    def json(self):
        return self._payload


class _FakeSession:
    """post 는 스크립트(응답 목록)를 차례로, get(폴링)은 poll 목록을 차례로 돌려준다.
    calls 에는 post 마다 실어 보낸 LEETCODE_SESSION 값을 남긴다(제출은 계정 기록에 남는 호출이다).

    쿠키 항아리는 진짜 RequestsCookieJar 다 — 서버가 `Domain=.leetcode.com` 으로 내려 주는 갱신 쿠키는
    우리가 `leetcode.com` 으로 넣은 것과 별개 항목으로 들어간다(실측). 그 차이를 흉내 내야 갱신 저장 결함이 보인다.
    """

    script = []
    polls = []
    calls = []
    refreshed_session = None  # 성공 응답에 실어 줄 새 LEETCODE_SESSION 값

    def __init__(self):
        self.cookies = RequestsCookieJar()
        self.headers = {}

    def post(self, url, data=None, timeout=None):
        self.calls.append(self.cookies.get("LEETCODE_SESSION", domain="leetcode.com"))
        response = self.script.pop(0)
        if response.status_code == 200 and self.refreshed_session:
            for jar in (self.cookies, response.cookies):
                jar.set("LEETCODE_SESSION", self.refreshed_session, domain=".leetcode.com", path="/")
        return response

    def get(self, url, timeout=None):
        return self.polls.pop(0)


@pytest.fixture
def fake(monkeypatch):
    _FakeSession.script, _FakeSession.polls, _FakeSession.calls = [], [], []
    _FakeSession.refreshed_session = None
    monkeypatch.setattr(judge.requests, "Session", _FakeSession)
    monkeypatch.setattr(judge.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(judge.settings, "leetcode_session", "env-session")
    monkeypatch.setattr(judge.settings, "leetcode_csrf_token", "env-csrf")
    return _FakeSession


def test_split_example_cases_two_parameters_groups_two_lines_per_case():
    assert judge.split_example_cases("[2,7]\n9\n[3,3]\n6", _TWO_PARAMETERS_METADATA) == ["[2,7]\n9", "[3,3]\n6"]


def test_split_example_cases_database_problem_keeps_one_line_per_case():
    # Database 문제는 예제마다 테이블 JSON 한 줄이다.
    assert judge.split_example_cases('{"headers":[]}\n{"rows":[]}', '{"database": true, "mysql": []}') == [
        '{"headers":[]}',
        '{"rows":[]}',
    ]


def test_split_example_cases_line_count_not_multiple_returns_single_case():
    assert judge.split_example_cases("[2,7]\n9\n[3,3]", _TWO_PARAMETERS_METADATA) == ["[2,7]\n9\n[3,3]"]


def test_run_examples_judge_case_count_mismatch_reports_failure(fake):
    # 채점기가 2케이스로 판정했는데 우리가 1케이스로 나눴다면(둘째 케이스가 틀려도) 통과로 보이면 안 된다.
    fake.script = [_Response({"interpret_id": "run_3"})]
    fake.polls = [
        _Response(
            {
                "state": "SUCCESS",
                "run_success": True,
                "status_msg": "Accepted",
                "code_answer": ["200", "{}"],
                "expected_code_answer": ["200", "null"],
                "compare_result": "10",
            }
        )
    ]
    result = judge.run_examples("second-highest-salary", "176", "mysql", "select 1", ["a\nb"])
    assert result["run_success"] is False
    assert result["cases"][0]["passed"] is False


def test_run_examples_compare_result_marks_each_case(fake):
    fake.script = [_Response({"interpret_id": "run_1"})]
    fake.polls = [
        _Response({"state": "PENDING"}),
        _Response(
            {
                "state": "SUCCESS",
                "run_success": True,
                "status_msg": "Accepted",
                "code_answer": ["[0,1]", "[9]"],
                "expected_code_answer": ["[0,1]", "[1,2]"],
                "compare_result": "10",
                "status_runtime": "0 ms",
            }
        ),
    ]

    result = judge.run_examples("two-sum", "1", "python3", "print(1)", ["[2,7]\n9", "[3,2,4]\n6"])

    assert result["cases"] == [
        {"input": "[2,7]\n9", "expected": "[0,1]", "actual": "[0,1]", "passed": True},
        {"input": "[3,2,4]\n6", "expected": "[1,2]", "actual": "[9]", "passed": False},
    ]


def test_run_examples_refreshed_session_cookie_is_stored(fake):
    fake.script = [_Response({"interpret_id": "run_2"})]
    fake.polls = [
        _Response(
            {
                "state": "SUCCESS",
                "run_success": True,
                "status_msg": "Accepted",
                "code_answer": ["[0,1]"],
                "expected_code_answer": ["[0,1]"],
                "compare_result": "1",
            }
        )
    ]
    fake.refreshed_session = "refreshed-session"

    judge.run_examples("two-sum", "1", "python3", "print(1)", ["[2,7]\n9"])

    assert db.get_stale_cache(judge.SESSION_CACHE_KEY) == {"session": "refreshed-session", "csrf": "env-csrf"}


def test_submit_solution_rejected_stored_session_retries_with_environment_session(fake):
    db.set_cache(judge.SESSION_CACHE_KEY, {"session": "stale", "csrf": "stale-csrf"})
    fake.script = [_Response({}, status=403), _Response({"submission_id": 77})]
    fake.polls = [_Response({"state": "SUCCESS", "status_msg": "Accepted"})]

    judge.submit_solution("two-sum", "1", "python3", "code")

    assert fake.calls == ["stale", "env-session"]


def test_submit_solution_wrong_answer_returns_failing_case(fake):
    fake.script = [_Response({"submission_id": 78})]
    fake.polls = [
        _Response(
            {
                "state": "SUCCESS",
                "status_msg": "Wrong Answer",
                "total_correct": 3,
                "total_testcases": 65,
                "last_testcase": "[3,3]\n6",
                "expected_output": "[0,1]",
                "code_output": "[1,1]",
            }
        )
    ]
    assert judge.submit_solution("two-sum", "1", "cpp", "code") == {
        "submission_id": "78",
        "url": "https://leetcode.com/submissions/detail/78/",
        "status_message": "Wrong Answer",
        "accepted": False,
        "total_correct": 3,
        "total_testcases": 65,
        "runtime": "",
        "memory": "",
        "error": "",
        "last_testcase": "[3,3]\n6",
        "expected_output": "[0,1]",
        "code_output": "[1,1]",
    }


def test_submit_solution_without_credentials_raises_without_calling_leetcode(fake, monkeypatch):
    monkeypatch.setattr(judge.settings, "leetcode_session", None)
    with pytest.raises(judge.LeetCodeSessionError):
        judge.submit_solution("two-sum", "1", "python3", "code")
    assert fake.calls == []
