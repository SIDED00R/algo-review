"""사용자가 남긴 것(담은 문제·메모·받은 힌트)을 다른 동작이 지우거나 덮지 않는 것."""

import pytest

import db
from config import settings
from llm import claude_client
from routes import problem_hint


def _save_review(reference):
    db.save_review(
        problem_id=int(reference),
        title="A+B",
        tier=1,
        tags=[],
        code="print(1)",
        feedback="",
        efficiency="good",
        platform="boj",
        problem_reference=reference,
    )


def test_save_review_saved_problem_removes_only_reviewed_one():
    db.save_problem_for_later("boj", "1000", 0, "제목", "")
    db.save_problem_for_later("boj", "1001", 0, "제목", "")
    db.save_problem_for_later("codeforces", "1000A", 0, "제목", "")

    _save_review("1000")

    assert {problem["problem_reference"] for problem in db.get_saved_problems()} == {"1001", "1000A"}


def test_save_problem_mark_favorite_only_keeps_note():
    db.save_problem_mark("boj", "1000", "기억할 것", None)
    db.save_problem_mark("boj", "1000", None, True)

    assert db.get_problem_mark("boj", "1000") == {"note": "기억할 것", "is_favorite": True}


@pytest.fixture
def hint_client(minimal_application, monkeypatch):
    """AI 대역은 부른 순서를 내용으로 돌려준다."""
    monkeypatch.setattr(settings, "openai_api_key", "test")
    calls = []

    def complete(system_prompt, user_prompt):
        calls.append(user_prompt)
        return f"{len(calls)}번째 호출"

    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", complete)
    application = minimal_application(problem_hint.router)

    def reveal(step):
        body = {"platform": "boj", "problem_reference": "1000", "title": "A+B", "statement": "합", "step": step}
        return application.post("/api/problem/hints", json=body)

    return reveal


def test_reveal_next_hint_received_step_returns_stored_content(hint_client):
    """다시 물으면 AI 사용량이 들고, 이미 본 힌트의 내용이 바뀐다."""
    hint_client(1)
    hint_client(2)

    assert hint_client(1).json() == {"step": 1, "content": "1번째 호출"}
