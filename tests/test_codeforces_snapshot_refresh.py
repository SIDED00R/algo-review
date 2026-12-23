"""CF problemset 스냅샷 교체.

강제 갱신은 성공했을 때만 스냅샷을 교체한다. 먼저 버리고 나중에 받으면 재다운로드 실패 시 정상 스냅샷까지 잃고,
그 뒤 CF 문제를 조회하는 기능(리뷰, 기록 저장, 번호로 찾기)이 요청마다 전체 다운로드를 재시도한다.
"""

import pytest
import requests

from clients import codeforces


def _build_problem(contest_id, index):
    return {"contestId": contest_id, "index": index, "name": f"{contest_id}{index}", "rating": 800, "tags": ["math"]}


class _ApiResponse:
    status_code = 200

    def __init__(self, problems):
        self._problems = problems

    def json(self):
        return {"status": "OK", "result": {"problems": self._problems, "problemStatistics": []}}


def _fake_get(*outcomes):
    """problemset.problems 응답을 차례로 돌려주는 requests.get 대역. 예외 항목은 던진다."""
    queue = list(outcomes)

    def get(url, params=None, headers=None, timeout=None):
        outcome = queue.pop(0)
        if isinstance(outcome, Exception):
            raise outcome
        return _ApiResponse(outcome)

    return get


def test_get_codeforces_problem_information_failed_refresh_keeps_previous_snapshot(monkeypatch):
    monkeypatch.setattr(
        codeforces.requests, "get", _fake_get([_build_problem(4, "A")], requests.ConnectionError("CF 장애"))
    )
    codeforces.get_codeforces_problem_information("4A")
    # 없는 문제 조회가 강제 갱신을 시도하고 실패한다.
    with pytest.raises(ValueError):
        codeforces.get_codeforces_problem_information("9999Z")

    assert codeforces.get_codeforces_problem_information("4A")["problem_reference"] == "4A"


def test_get_codeforces_problem_information_successful_refresh_finds_new_problem(monkeypatch):
    """스냅샷은 기동 시점에 고정되므로 그 뒤 열린 대회의 문제는 갱신 후 재조회로 찾는다."""
    monkeypatch.setattr(
        codeforces.requests,
        "get",
        _fake_get([_build_problem(4, "A")], [_build_problem(4, "A"), _build_problem(1900, "B")]),
    )
    codeforces.get_codeforces_problem_information("4A")

    assert codeforces.get_codeforces_problem_information("1900B")["problem_reference"] == "1900B"
