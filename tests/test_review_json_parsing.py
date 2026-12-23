r"""LLM 이 준 본문을 dict 로 읽는 경로.

Gemini 호환 엔드포인트는 `response_format={"type":"json_object"}` 를 줘도 문자열 값
안의 이스케이프까지 강제하지 않는다. 모델이 복잡도를 LaTeX 로 적으면 `$O(N \log N)$`
처럼 이스케이프되지 않은 백슬래시가 들어가고, `json.loads` 는 `Invalid \escape` 로 죽는다.
finish_reason 은 `stop` 이라 토큰 초과 가드에도 걸리지 않는다.
"""

from llm.code_review import parse_review_json


def test_parse_review_json_stray_backslash_is_escaped_and_valid_escapes_kept():
    """복구가 유효한 이스케이프까지 이중화하면 본문이 조용히 망가진다."""
    raw = r'{"feedback": "C:\\Users 와 \log 와 줄\n뒤"}'
    assert parse_review_json(raw)["feedback"] == "C:\\Users 와 \\log 와 줄\n뒤"


def test_parse_review_json_uppercase_fence_with_spaces_is_stripped():
    assert parse_review_json('  ```JSON \n{"efficiency": "ok"}\n```\n') == {"efficiency": "ok"}
