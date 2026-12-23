"""/api/problem/leetcode 번역 실패. 원문으로 보여 주고, 실패 결과는 60초만 캐시해 그 뒤에 다시 번역한다.

LLM 은 Claude 호출과 OpenAI 호환 클라이언트를, 본문 수집은 clients 의 수집 함수를 대역으로 끊는다.
"""

import clients as api_client
from llm import claude_client, statement_translator
from routes import problem_cache, problem_leetcode

_RAW = {
    "title": "Two Sum",
    "problem_id": 1,
    "difficulty": "Easy",
    "tier": 1,
    "category": "Algorithms",
    "is_paid_only": False,
    "content_html": "<p>hi</p>",
    "tags": ["Array"],
    "url": "https://leetcode.com/problems/two-sum/",
}


class _Clock:
    """problem_cache 가 보는 현재 시각."""

    seconds = 1_000_000.0

    def time(self):
        return self.seconds


def _fail_to_create_client():
    raise RuntimeError("quota")


def test_get_leetcode_problem_translation_failure_shows_original_and_retries_after_60_seconds(
    minimal_application, monkeypatch
):
    clock = _Clock()
    monkeypatch.setattr(problem_cache, "time", clock)
    monkeypatch.setattr(api_client, "scrape_leetcode_problem", lambda slug: dict(_RAW))
    monkeypatch.setattr(claude_client, "is_configured", lambda: False)
    monkeypatch.setattr(statement_translator, "get_client", _fail_to_create_client)
    client = minimal_application(problem_leetcode.router)

    failed = client.get("/api/problem/leetcode/translation-retry").json()
    monkeypatch.setattr(claude_client, "is_configured", lambda: True)
    monkeypatch.setattr(claude_client, "complete", lambda system_prompt, user_prompt: "<p>번역</p>")
    clock.seconds = 1_000_059.0
    cached = client.get("/api/problem/leetcode/translation-retry").json()
    clock.seconds = 1_000_061.0
    retried = client.get("/api/problem/leetcode/translation-retry").json()

    assert [failed["content_html_ko"], cached["content_html_ko"], retried["content_html_ko"]] == [
        "<p>hi</p>",
        "<p>hi</p>",
        "<p>번역</p>",
    ]
