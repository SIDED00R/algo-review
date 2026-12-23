"""/api/review-imported — 문제 본문 해석, 코드 길이 상한, 선점한 가져온 기록의 복구.

LLM 은 Claude 호출을, 본문 수집은 clients 의 수집 함수를 대역으로 끊는다.
"""

import json

import pytest

import clients
import db
from config import settings
from llm import claude_client
from routes import solved as solved_route

_SOLVED_BOJ = dict(
    problem_id=1000,
    title="A+B",
    tier=1,
    tier_name="Bronze V",
    tags=["arithmetic"],
    code="print(1)",
    language="Python 3",
    platform="boj",
    problem_reference="1000",
)
_LLM_ANSWER = json.dumps(
    {
        "feedback": "좋다",
        "efficiency": "good",
        "complexity": "O(1)",
        "better_algorithm": "",
        "strengths": ["간결"],
        "weaknesses": [],
    }
)


@pytest.fixture
def minimal_client(monkeypatch, minimal_application):
    monkeypatch.setattr(settings, "openai_api_key", "sk-test")
    return minimal_application(solved_route.router)


def _capture_llm_prompts(monkeypatch):
    """Claude 호출 대역 — 받은 사용자 프롬프트를 기록하고 고정 응답을 돌려준다."""
    prompts = {}

    def _complete(system_prompt, user_prompt):
        prompts["user"] = user_prompt
        return _LLM_ANSWER

    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", _complete)
    return prompts


def test_review_imported_scrape_failure_string_kept_out_of_llm_prompt(minimal_client, monkeypatch):
    """수집 함수는 예외 대신 실패 문자열을 돌려준다. 그 문자열이 문제 설명 자리에 들어가면 리뷰가 그 위에서 나간다."""
    monkeypatch.setattr(
        clients, "get_problem_statement", lambda problem_id: "크롤링 실패: 404 Client Error: Not Found for url: ..."
    )
    prompts = _capture_llm_prompts(monkeypatch)
    db.save_solved_problem(**_SOLVED_BOJ)

    minimal_client.post("/api/review-imported/boj/1000")

    assert "크롤링 실패" not in prompts["user"]


def test_review_imported_code_over_50000_characters_returns_400_without_llm_call(minimal_client, monkeypatch):
    """가져온 코드는 요청 검증 없이 저장된다. 막지 않으면 큰 소스가 그대로 유료 LLM 프롬프트가 된다."""
    monkeypatch.setattr(clients, "get_problem_statement", lambda problem_id: "본문")
    prompts = _capture_llm_prompts(monkeypatch)
    db.save_solved_problem(**{**_SOLVED_BOJ, "code": "x" * 50_001})

    response = minimal_client.post("/api/review-imported/boj/1000")

    assert response.status_code == 400
    assert prompts == {}


def test_review_imported_import_during_review_leaves_no_duplicate_row(minimal_client, monkeypatch):
    """리뷰가 도는 동안 가져오기가 돌면 그 문제는 어느 표에도 없어 새 문제로 다시 들어온다."""
    monkeypatch.setattr(clients, "get_problem_statement", lambda problem_id: "본문")

    def _import_while_reviewing(system_prompt, user_prompt):
        db.save_solved_problem(**_SOLVED_BOJ)
        return _LLM_ANSWER

    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", _import_while_reviewing)
    db.save_solved_problem(**_SOLVED_BOJ)

    response = minimal_client.post("/api/review-imported/boj/1000")

    assert response.status_code == 200
    assert db.get_solved_history()["problems"] == []


def test_review_imported_review_fails_restores_claimed_row_with_original_times(minimal_client):
    """리뷰를 시작하며 지운(선점한) 행은 실패하면 되돌린다. imported_at 이 지금 시각으로 덮이면 목록 순서가 바뀐다."""
    times = {"imported_at": "2026-01-01T00:00:00+00:00", "solved_at": "2025-05-05T00:00:00+00:00"}
    db.save_solved_problem(**{**_SOLVED_BOJ, "code": "", **times})

    minimal_client.post("/api/review-imported/boj/1000")

    restored = db.get_solved_problem("boj", "1000")
    assert restored["title"] == "A+B"
    assert {name: restored[name] for name in times} == times
