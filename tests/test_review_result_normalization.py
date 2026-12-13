"""LLM 이 null 을 준 필드의 정규화와 저장.

리스트 필드의 None 은 `json.dumps(None)` 이 문자열 `"null"` 을 만들어 NOT NULL 을 조용히 통과한다.
정규화는 생산자(analyzer) 한 곳에서 끝내고, dict 를 직접 받는 저장 함수 둘은 각자 한 번 더 막는다.
"""

from sqlalchemy import select

import analyzer
import db
from db.connection import open_session
from db.tables import Review

_NULLED = {
    "efficiency": None,
    "complexity": None,
    "space_complexity": None,
    "better_algorithm": None,
    "feedback": None,
    "strengths": None,
    "weaknesses": None,
}
_BASE = dict(
    problem_id=1000,
    title="A+B",
    tier=1,
    tags=["math"],
    code="print(1)",
    platform="boj",
    problem_reference="1000",
    tier_name="Bronze V",
    language="Python 3",
)


def test_normalize_review_result_null_fields_become_storable_defaults():
    assert analyzer.normalize_review_result(dict(_NULLED)) == {
        "efficiency": "ok",
        "complexity": "",
        "space_complexity": "",
        "better_algorithm": "",
        "feedback": "",
        "strengths": [],
        "weaknesses": [],
    }


def test_normalize_review_result_string_in_list_field_becomes_empty_list():
    normalized = analyzer.normalize_review_result({"strengths": "not a list", "weaknesses": "not a list"})
    assert (normalized["strengths"], normalized["weaknesses"]) == ([], [])


def test_update_pending_review_null_lists_store_empty_lists():
    """대기 행 채우기는 두 번째 저장 경로다 — save_review 만 막으면 여기가 뚫린다."""
    db.save_review(**_BASE, feedback="", efficiency=db.PENDING_EFFICIENCY)

    target = db.get_reviews_by_problem("boj", "1000")[0]["id"]
    assert db.update_pending_review("boj", "1000", dict(_NULLED, efficiency="good"), review_id=target)

    row = db.get_reviews_by_problem("boj", "1000")[0]
    assert (row["strengths"], row["weaknesses"]) == ([], [])


def test_save_review_null_lists_store_empty_json_arrays():
    """API 응답이 아니라 컬럼 값을 직접 본다 — 정규화가 읽기 쪽에만 있으면 통과해 버린다."""
    db.save_review(**dict(_BASE, tags=None), feedback="f", efficiency="good", strengths=None, weaknesses=None)

    with open_session() as session:
        stored = session.execute(select(Review.strengths, Review.weaknesses, Review.tags)).one()
    assert tuple(stored) == ("[]", "[]", "[]")
