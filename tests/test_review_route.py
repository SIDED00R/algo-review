"""/api/review 의 입력 검증 — 빈 코드는 문제 조회·LLM 호출보다 먼저 400 이다."""
import pytest

from routes import review

_BODY = {"platform": "boj", "problem_id": 1000, "code": "print(1)", "language": "Python 3"}


@pytest.mark.parametrize("code", ["", "   "])
def test_empty_code_is_400_before_any_external_work(minimal_app, monkeypatch, code):
    def _must_not_run(*a, **k):
        pytest.fail("빈 코드인데 외부 작업이 시작됐다")

    monkeypatch.setattr(review, "require_openai_key", _must_not_run)
    monkeypatch.setattr(review, "resolve_problem_info", _must_not_run)
    monkeypatch.setattr(review.analyzer, "analyze_code", _must_not_run)

    r = minimal_app(review.router).post("/api/review", json={**_BODY, "code": code})

    assert r.status_code == 400
    assert "코드" in r.json()["detail"]
