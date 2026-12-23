"""재리뷰 라우트 — 리뷰 결과를 쓸 회차와 다시 올리는 README 본문.

LLM 은 Claude 호출을, GitHub 는 커밋 함수를 대역으로 끊는다.
"""

import json

import pytest

import clients
import db
from config import settings
from definitions.review_efficiency import PENDING_EFFICIENCY
from llm import claude_client
from routes import rereview

_LLM_ANSWER = json.dumps(
    {
        "efficiency": "poor",
        "complexity": "O(N^2)",
        "better_algorithm": "",
        "feedback": "피드백",
        "strengths": [],
        "weaknesses": [],
    }
)


@pytest.fixture
def minimal_client(minimal_application):
    return minimal_application(rereview.router)


def _save(efficiency, **overrides):
    arguments = {
        "problem_id": 1000,
        "title": "A+B",
        "tier": 1,
        "tags": ["구현"],
        "code": "print(1)",
        "feedback": "",
        "efficiency": efficiency,
        "problem_reference": "1000",
        "language": "Python 3",
    }
    arguments.update(overrides)
    db.save_review(**arguments)


def _capture_github_push(monkeypatch):
    """GitHub 커밋 대역 — 올린 파일을 기록한다. 저장소는 저장된 연결 정보로 정한다."""
    db.save_github_settings("tok", "me", "me/solutions")
    pushed = {}

    def _push(repository, token, files, commit_message):
        pushed["files"] = files
        return True

    monkeypatch.setattr(clients, "push_files_to_github", _push)
    return pushed


def _install_fake_llm(monkeypatch, complete):
    """Claude 호출 대역. 돌려준 JSON 은 code_review 가 실제로 해석한다."""
    monkeypatch.setattr(settings, "openai_api_key", "test-key")
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", complete)


def test_rereview_latest_round_without_statement_pushes_earlier_round_statement(minimal_client, monkeypatch, at_time):
    """스크래핑이 빈 섹션을 돌려줄 때 그대로 README 를 재생성하면 이미 올라가 있던 문제 설명을 지운다."""
    at_time("2026-01-01T00:00:00")
    _save("good", feedback="f", problem_statement="【문제】\n두 정수 A와 B를 입력받아 A+B를 출력한다.")
    at_time("2026-01-02T00:00:00")
    _save("good", feedback="f2", problem_statement="")
    pushed = _capture_github_push(monkeypatch)
    monkeypatch.setattr(clients, "get_boj_problem_sections", lambda problem_id: {"description": ""})
    monkeypatch.setattr(clients, "get_github_file_sha", lambda repository, path, token: None)

    minimal_client.post("/api/rereview/boj/1000")

    assert "두 정수 A와 B를 입력받아 A+B를 출력한다." in pushed["files"][0]["content"]


def test_rereview_new_pending_round_during_llm_call_result_and_push_use_reviewed_round(
    minimal_client, monkeypatch, at_time
):
    """LLM 이 도는 사이 같은 문제의 대기 회차가 하나 더 쌓여도 결과와 README 는 리뷰한 회차의 것이어야 한다.
    최신 대기 행에 쓰면 리뷰한 적 없는 코드가 리뷰 결과를 갖고 그대로 GitHub 에 올라간다."""
    at_time("2026-01-01T00:00:00")
    _save(PENDING_EFFICIENCY, code="코드 A", problem_statement="문제 본문")
    pushed = _capture_github_push(monkeypatch)

    def _answer_while_user_resubmits(system_prompt, user_prompt):
        at_time("2026-01-02T00:00:00")
        _save(PENDING_EFFICIENCY, code="코드 B")
        return _LLM_ANSWER

    _install_fake_llm(monkeypatch, _answer_while_user_resubmits)

    minimal_client.post("/api/rereview/boj/1000")

    rounds = db.get_reviews_by_problem("boj", "1000")
    assert len(rounds) == 2
    assert (rounds[1]["code"], rounds[1]["efficiency"]) == ("코드 A", "poor")
    assert (rounds[0]["code"], rounds[0]["efficiency"]) == ("코드 B", PENDING_EFFICIENCY)
    assert pushed["files"][1]["content"] == "코드 A"
