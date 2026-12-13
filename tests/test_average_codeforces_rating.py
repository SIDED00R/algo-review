"""통계·추천이 쓰는 CF 평균 레이팅."""

import db


def _save_codeforces_review(tier_name):
    db.save_review(
        problem_id=1,
        title="A",
        tier=0,
        tags=[],
        code="print(1)",
        feedback="f",
        efficiency="poor",
        platform="codeforces",
        problem_reference="4A",
        tier_name=tier_name,
    )


def test_get_average_codeforces_rating_latest_resubmission_unrated_uses_earlier_rating(at_time):
    at_time("2024-01-01T00:00:00")
    _save_codeforces_review("Codeforces 1600")
    at_time("2024-01-02T00:00:00")
    _save_codeforces_review("Codeforces Unrated")

    assert db.get_average_codeforces_rating() == 1600.0
