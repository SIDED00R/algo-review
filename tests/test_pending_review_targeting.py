"""'리뷰 대기' 채우기는 이미 채워진 회차를 덮어쓰지 않는다."""

import db
from definitions.review_efficiency import PENDING_EFFICIENCY

_RESULT_FOR_A = {
    "efficiency": "poor",
    "complexity": "O(n^2)",
    "better_algorithm": "정렬 후 투 포인터",
    "feedback": "코드 A 에 대한 리뷰",
    "strengths": ["A 의 장점"],
    "weaknesses": ["A 의 단점"],
}


def _save_pending(code, at_time, when):
    at_time(when)
    db.save_review(
        problem_id=1000,
        title="문제",
        tier=10,
        tags=["dp"],
        code=code,
        feedback="",
        efficiency=PENDING_EFFICIENCY,
        platform="boj",
        problem_reference="1000",
        tier_name="",
        language="Python 3",
    )


def test_update_pending_review_round_already_filled_refused_and_first_result_kept(at_time):
    """두 요청이 같은 회차를 채우면 뒤늦은 쪽이 앞선 결과를 덮어쓰면 안 된다."""
    _save_pending("코드 A", at_time, "2026-01-01T00:00:00")
    target = db.get_reviews_by_problem("boj", "1000")[0]
    db.update_pending_review("boj", "1000", _RESULT_FOR_A, review_id=target["id"])
    late = dict(_RESULT_FOR_A, feedback="뒤늦게 도착한 두 번째 리뷰", efficiency="good")

    refused = db.update_pending_review("boj", "1000", late, review_id=target["id"])

    row = db.get_reviews_by_problem("boj", "1000")[0]
    assert refused is False
    assert (row["feedback"], row["efficiency"]) == ("코드 A 에 대한 리뷰", "poor")
