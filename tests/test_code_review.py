"""analyze_code 가 LLM 응답을 읽어 저장 가능한 값으로 맞추는 경로.

JSON 모드도 문자열 안의 이스케이프까지 보장하지 않는다.
"""

import json
from types import SimpleNamespace

import pytest

from llm import claude_client, code_review

_PROBLEM = {
    "platform": "boj",
    "problem_reference": "1000",
    "title": "A+B",
    "tier": 1,
    "tier_name": "Bronze V",
    "tags": ["수학"],
}


def _fail_on_paid_call():
    raise AssertionError("Claude 의 답을 읽지 못해 유료 엔드포인트로 넘어갔다")


@pytest.fixture
def review_with_answer(monkeypatch):
    """Claude 가 answer 로 답했을 때 analyze_code 가 주는 리뷰."""
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(code_review, "get_client", _fail_on_paid_call)

    def _analyze(answer: str) -> dict:
        monkeypatch.setattr(claude_client, "complete", lambda system_prompt, user_prompt: answer)
        return code_review.analyze_code(_PROBLEM, "두 수를 더하시오.", "print(1)", "Python 3")

    return _analyze


def test_analyze_code_stray_backslash_is_escaped_and_valid_escapes_kept(review_with_answer):
    """복구가 유효한 이스케이프까지 이중화하면 본문이 조용히 망가진다."""
    review = review_with_answer(r'{"feedback": "C:\\Users 와 \log 와 줄\n뒤"}')

    assert review["feedback"] == "C:\\Users 와 \\log 와 줄\n뒤"


def test_analyze_code_uppercase_fence_with_spaces_is_stripped(review_with_answer):
    review = review_with_answer('  ```JSON \n{"efficiency": "good"}\n```\n')

    assert review["efficiency"] == "good"


def test_analyze_code_null_fields_become_storable_defaults(review_with_answer):
    answer = {
        "efficiency": None,
        "complexity": None,
        "space_complexity": None,
        "better_algorithm": None,
        "feedback": None,
        "strengths": None,
        "weaknesses": None,
    }

    assert review_with_answer(json.dumps(answer)) == {
        "efficiency": "ok",
        "complexity": "",
        "space_complexity": "",
        "better_algorithm": "",
        "feedback": "",
        "strengths": [],
        "weaknesses": [],
    }


def test_analyze_code_string_in_list_field_becomes_empty_list(review_with_answer):
    review = review_with_answer('{"strengths": "not a list", "weaknesses": "not a list"}')

    assert (review["strengths"], review["weaknesses"]) == ([], [])


def test_analyze_code_openai_answer_is_json_array_raises_value_error(monkeypatch):
    choice = SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content="[]"))
    completions = SimpleNamespace(create=lambda **options: SimpleNamespace(choices=[choice]))
    monkeypatch.setattr(claude_client, "is_configured", lambda: False)
    monkeypatch.setattr(
        code_review, "get_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=completions))
    )

    with pytest.raises(ValueError):
        code_review.analyze_code(_PROBLEM, "두 수를 더하시오.", "print(1)", "Python 3")
