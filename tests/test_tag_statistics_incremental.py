"""리뷰 저장이 tag_stats 표에 더하는 증분 집계를 **표에서 직접** 읽어 고정한다.

`db.get_tag_statistics()` 는 표를 주기적으로 전면 재계산한다. 재계산에는 60초 쿨다운이 있어
그 사이 사용자가 보는 값은 증분 결과다. 재계산을 거치지 않는 읽기로 증분만 본다.
"""

from sqlalchemy import select

import db
from db.connection import open_session
from db.tables import TagStatistic


def read_raw_tag_statistics() -> dict:
    """tag_stats 표를 그대로 읽는다 — 재계산을 타지 않는다."""
    with open_session() as session:
        return {
            row.tag: {"good": row.good_count, "poor": row.poor_count, "total": row.total_count}
            for row in session.scalars(select(TagStatistic)).all()
        }


def add_review(**overrides):
    arguments = {
        "problem_id": 1,
        "title": "문제",
        "tier": 10,
        "tags": ["dp"],
        "code": "print(1)",
        "feedback": "f",
        "efficiency": "good",
        "platform": "boj",
        "problem_reference": "1",
        "tier_name": "",
    }
    arguments.update(overrides)
    db.save_review(**arguments)


def test_save_review_first_boj_submission_increments_tag_statistics():
    add_review(tags=["dp", "greedy"], efficiency="good")
    statistics = read_raw_tag_statistics()
    assert statistics["dp"] == {"good": 1, "poor": 0, "total": 1}
    assert statistics["greedy"] == {"good": 1, "poor": 0, "total": 1}


def test_save_review_ok_verdict_counted_as_poor():
    """good 이 아닌 것은 전부 poor 다. 증분과 전면 재계산이 같은 규칙이라야 재계산 전후로 값이 흔들리지 않는다."""
    add_review(tags=["dp"], efficiency="ok")
    assert read_raw_tag_statistics()["dp"] == {"good": 0, "poor": 1, "total": 1}

    db.reset_tag_statistics_rebuild_flag()
    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 0, "poor_count": 1, "total_count": 1}]


def test_save_review_resubmission_does_not_increment(at_time):
    at_time("2026-01-01T00:00:00")
    add_review(tags=["dp"], efficiency="good")
    at_time("2026-01-02T00:00:00")
    add_review(tags=["dp"], efficiency="poor")
    # 한 문제는 한 번만 센다 — 재제출로 통계가 부풀면 취약 태그 순위가 흔들린다.
    assert read_raw_tag_statistics()["dp"] == {"good": 1, "poor": 0, "total": 1}


def test_save_review_pending_round_does_not_increment():
    """판정이 없는 대기 행을 세면 통계가 poor 쪽으로 왜곡된다."""
    add_review(tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    assert read_raw_tag_statistics() == {}


def test_save_review_codeforces_does_not_increment():
    """tag_stats 는 BOJ 전용이다 — CF 태그는 별도 경로로 센다."""
    add_review(platform="codeforces", problem_reference="4A", tags=["math"], tier=0, tier_name="Codeforces 800")
    assert read_raw_tag_statistics() == {}


def test_save_review_after_pending_round_increments_once(at_time):
    """대기 등록 뒤 리뷰 탭에서 다시 리뷰하면 대기 행이 있어도 그 리뷰가 첫 집계다."""
    at_time("2026-01-01T00:00:00")
    add_review(tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    at_time("2026-01-02T00:00:00")
    add_review(tags=["dp"], efficiency="good")
    assert read_raw_tag_statistics()["dp"] == {"good": 1, "poor": 0, "total": 1}


def test_update_pending_review_first_review_increments_once(at_time):
    """대기로 올린 뒤 나중에 리뷰를 채우면, 미뤘던 첫 집계가 그때 수행된다."""
    at_time("2026-01-01T00:00:00")
    add_review(tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    target = db.get_reviews_by_problem("boj", "1")[0]["id"]
    assert read_raw_tag_statistics() == {}

    db.update_pending_review("boj", "1", {"efficiency": "good"}, review_id=target)
    assert read_raw_tag_statistics()["dp"] == {"good": 1, "poor": 0, "total": 1}


def test_update_pending_review_already_reviewed_problem_does_not_increment(at_time):
    """이미 리뷰된 문제의 대기 회차를 채우는 것은 재제출이다 — 다시 세면 안 된다."""
    at_time("2026-01-01T00:00:00")
    add_review(tags=["dp"], efficiency="good")
    at_time("2026-01-02T00:00:00")
    add_review(tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    target = db.get_reviews_by_problem("boj", "1")[0]["id"]

    db.update_pending_review("boj", "1", {"efficiency": "poor"}, review_id=target)
    assert read_raw_tag_statistics()["dp"] == {"good": 1, "poor": 0, "total": 1}


def test_save_review_second_problem_adds_to_tag_counts(at_time):
    at_time("2026-01-01T00:00:00")
    add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    at_time("2026-01-02T00:00:00")
    add_review(problem_id=2, problem_reference="2", tags=["dp"], efficiency="poor")
    assert read_raw_tag_statistics()["dp"] == {"good": 1, "poor": 1, "total": 2}
