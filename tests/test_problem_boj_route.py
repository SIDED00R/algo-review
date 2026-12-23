"""/api/problem/boj — 외국어 본문만 번역하고, 끝난 번역은 DB 에 남겨 인스턴스가 새로 떠도 다시 번역하지 않는다.

LLM 은 Claude 호출을, 본문 수집은 clients 의 수집 함수를 대역으로 끊는다.
"""

import pytest

import clients as api_client
from llm import claude_client, statement_translator
from routes import problem_boj
from routes.problem_cache import viewer_cache

_KOREAN = {"statement": "<p>두 정수를 더하는 프로그램을 작성하시오.</p>", "limit": "<p>min ≤ max</p>"}
_FOREIGN = {"statement": "<p>Print 2<sup>31</sup> for each $N$.</p>", "input": "<p>$N$ $M$</p>", "hint": ""}
_ANSWER = "<p>각 ⟦0⟧개마다 2<sup>31</sup> 을 출력하시오.</p>"


@pytest.fixture
def open_problem(minimal_application, monkeypatch):
    """본문을 주면 문제를 한 번 열어 (응답, 그동안 번역기에 보낸 글 수)를 준다."""
    sent = []

    def translate(system_prompt, user_prompt):
        sent.append(user_prompt)
        return _ANSWER

    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", translate)
    client = minimal_application(problem_boj.router)

    def _open(sections_html):
        raw = {
            "problem_id": 6858,
            "title": "Teen",
            "time_limit": "1 초",
            "memory_limit": "128 MB",
            "sections_html": sections_html,
            "sections_text": dict.fromkeys(sections_html, "원문"),
            "samples": [{"input": "Print", "output": "case"}],
            "url": "https://www.acmicpc.net/problem/6858",
        }
        monkeypatch.setattr(api_client, "scrape_boj_problem", lambda number: raw)
        sent.clear()
        return client.get("/api/problem/boj/6858").json(), len(sent)

    return _open


def test_get_boj_problem_korean_statement_is_not_sent_to_translator(open_problem):
    data, sent_count = open_problem(_KOREAN)

    assert (data["statement_sections_html"], data["translation_failed"], sent_count) == (_KOREAN, False, 0)


def test_get_boj_problem_foreign_statement_translates_prose_only(open_problem):
    data, sent_count = open_problem(_FOREIGN)

    assert sent_count == 1  # 수식뿐인 입력 섹션과 빈 힌트는 보내지 않는다
    assert data["statement_sections_html"]["input"] == "<p>$N$ $M$</p>"
    assert data["statement_sections_ko"]["statement"] == "각 $N$개마다 2^{31} 을 출력하시오."
    assert data["samples"] == [{"input": "Print", "output": "case"}]


def test_get_boj_problem_translation_survives_restart(open_problem):
    first, _ = open_problem(_FOREIGN)
    viewer_cache.clear()
    second, sent_count = open_problem(_FOREIGN)

    assert (second, sent_count) == (first, 0)


@pytest.mark.parametrize(
    ("answer", "translation_failed"),
    [
        (_FOREIGN["statement"], True),  # 번역기가 원문을 그대로 돌려줬다
        (f"{_ANSWER}\n\n{statement_translator.TRUNCATION_NOTICE}", False),  # 출력 상한에 걸려 잘렸다
    ],
)
def test_get_boj_problem_incomplete_translation_is_not_stored(open_problem, monkeypatch, answer, translation_failed):
    """온전하지 않은 번역을 DB 에 남기면 그 문제는 저장 기간 내내 그 상태로 나온다."""
    with monkeypatch.context() as patch:
        patch.setattr(statement_translator, "ask_claude", lambda system_prompt, user_prompt: answer)
        first, _ = open_problem(_FOREIGN)
    viewer_cache.clear()
    second, sent_count = open_problem(_FOREIGN)

    assert first["translation_failed"] is translation_failed
    assert (second["translation_failed"], sent_count) == (False, 1)
