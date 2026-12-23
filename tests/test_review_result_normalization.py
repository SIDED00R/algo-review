"""LLM 이 null 을 준 필드의 정규화.

리스트 필드의 None 은 `json.dumps(None)` 이 문자열 `"null"` 을 만들어 NOT NULL 을 조용히 통과한다.
"""

from llm import code_review

_NULLED = {
    "efficiency": None,
    "complexity": None,
    "space_complexity": None,
    "better_algorithm": None,
    "feedback": None,
    "strengths": None,
    "weaknesses": None,
}


def test_normalize_review_result_null_fields_become_storable_defaults():
    assert code_review.normalize_review_result(dict(_NULLED)) == {
        "efficiency": "ok",
        "complexity": "",
        "space_complexity": "",
        "better_algorithm": "",
        "feedback": "",
        "strengths": [],
        "weaknesses": [],
    }


def test_normalize_review_result_string_in_list_field_becomes_empty_list():
    normalized = code_review.normalize_review_result({"strengths": "not a list", "weaknesses": "not a list"})
    assert (normalized["strengths"], normalized["weaknesses"]) == ([], [])
