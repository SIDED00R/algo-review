"""리뷰의 덮어쓰기(대기 회차 채우기)와 집계(태그 통계 재계산, 취약 태그 데이터)."""

import db
import db.tables
from db.connection import open_session
from definitions.review_efficiency import PENDING_EFFICIENCY

_RESULT_FOR_A = {
    "efficiency": "poor",
    "complexity": "O(n^2)",
    "better_algorithm": "정렬 후 투 포인터",
    "feedback": "코드 A 에 대한 리뷰",
    "strengths": ["A 의 장점"],
    "weaknesses": ["A 의 단점"],
}


def _get_latest_id(problem_reference, platform="boj"):
    """호출부(routes/rereview.py)가 집는 회차 — 목록의 첫 행이 최신이다."""
    return db.get_reviews_by_problem(platform, problem_reference)[0]["id"]


def _add_review(**overrides):
    arguments = {
        "problem_id": 1000,
        "title": "테스트 문제",
        "tier": 10,
        "tags": ["dp", "greedy"],
        "code": "print(1)",
        "feedback": "좋음",
        "efficiency": "good",
        "platform": "boj",
        "problem_reference": None,
        "tier_name": "",
    }
    arguments.update(overrides)
    db.save_review(**arguments)


def test_update_pending_review_pending_round_filled_in_place():
    _add_review(
        problem_id=1,
        problem_reference="1",
        tags=["dp"],
        efficiency=PENDING_EFFICIENCY,
        feedback="",
        language="Python 3",
    )
    assert (
        db.update_pending_review(
            "boj",
            "1",
            {
                "efficiency": "good",
                "complexity": "O(N)",
                "space_complexity": "O(1)",
                "better_algorithm": None,
                "feedback": "좋은 풀이",
                "strengths": ["명확함"],
                "weaknesses": [],
            },
            review_id=_get_latest_id("1"),
        )
        is True
    )

    rows = db.get_reviews_by_problem("boj", "1")
    assert len(rows) == 1  # 행을 새로 쌓지 않아 제출 회차가 늘지 않는다
    assert rows[0]["efficiency"] == "good"
    assert rows[0]["complexity"] == "O(N)"
    assert rows[0]["space_complexity"] == "O(1)"
    assert rows[0]["better_algorithm"] == ""
    assert rows[0]["feedback"] == "좋은 풀이"
    assert rows[0]["strengths"] == ["명확함"]
    assert rows[0]["language"] == "Python 3"


def test_update_pending_review_round_already_filled_refused_and_first_result_kept():
    """두 요청이 같은 회차를 채우면 뒤늦은 쪽이 앞선 결과를 덮어쓰면 안 된다."""
    _add_review(
        problem_reference="1000", code="코드 A", efficiency=PENDING_EFFICIENCY, feedback="", language="Python 3"
    )
    target = db.get_reviews_by_problem("boj", "1000")[0]
    db.update_pending_review("boj", "1000", _RESULT_FOR_A, review_id=target["id"])
    late = dict(_RESULT_FOR_A, feedback="뒤늦게 도착한 두 번째 리뷰", efficiency="good")

    refused = db.update_pending_review("boj", "1000", late, review_id=target["id"])

    row = db.get_reviews_by_problem("boj", "1000")[0]
    assert refused is False
    assert (row["feedback"], row["efficiency"]) == ("코드 A 에 대한 리뷰", "poor")


def test_get_tag_weakness_data_codeforces_pending_round_counted_as_solved_only():
    _add_review(
        problem_id=1,
        platform="codeforces",
        problem_reference="1A",
        tags=["math"],
        efficiency="good",
        tier_name="Codeforces 800",
    )
    _add_review(
        problem_id=2,
        platform="codeforces",
        problem_reference="2B",
        tags=["math"],
        efficiency=PENDING_EFFICIENCY,
        tier_name="Codeforces 900",
    )
    row = db.get_tag_weakness_data("codeforces")[0]
    assert row["solve_count"] == 2  # 푼 문제 수에는 포함된다
    assert row["poor_ratio"] == 0.0  # 판정 비율에는 섞이지 않는다


def test_get_tag_statistics_rebuild_resubmission_counted_once():
    """재계산 기준이 증분 집계와 같아야 재계산 전후로 숫자가 흔들리지 않는다."""
    _add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    _add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="poor")  # 재제출
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 0, "total_count": 1}]


def test_get_tag_statistics_rebuild_codeforces_and_pending_rows_skipped():
    _add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    _add_review(
        problem_id=0,
        platform="codeforces",
        problem_reference="4A",
        tags=["dp"],
        efficiency="poor",
        tier_name="Codeforces 800",
    )
    _add_review(problem_id=3, problem_reference="3", tags=["dp"], efficiency=PENDING_EFFICIENCY)
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 0, "total_count": 1}]


def test_get_tag_statistics_rebuild_pending_first_round_counts_next_judged_round(at_time):
    """재계산 기준은 증분 집계와 같은 첫 non-pending 행이다.

    "created_at 최소 행" 을 첫 제출로 보면 그 행이 대기 행이라 문제 전체가 집계에서 빠진다.
    """
    at_time("2024-01-02T00:00:00")
    _add_review(problem_id=2, problem_reference="2", tags=["dp"], efficiency=PENDING_EFFICIENCY)
    at_time("2024-01-03T00:00:00")
    _add_review(problem_id=2, problem_reference="2", tags=["dp"], efficiency="poor")
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 0, "poor_count": 1, "total_count": 1}]


def test_get_tag_weakness_data_codeforces_ignores_boj_verdicts(at_time):
    """태그 이름이 겹쳐도(`math`·`dp`·`greedy` 등) BOJ 의 판정이 CF 추천 점수로 새면 안 된다."""
    at_time("2024-01-01T00:00:00")
    _add_review(problem_id=1, problem_reference="1", tags=["math"], efficiency="poor")
    at_time("2024-01-02T00:00:00")
    _add_review(
        problem_id=0,
        problem_reference="4A",
        platform="codeforces",
        tags=["math"],
        efficiency="good",
        tier=0,
        tier_name="Codeforces 800",
    )
    at_time("2024-01-03T00:00:00")
    _add_review(
        problem_id=0,
        problem_reference="5A",
        platform="codeforces",
        tags=["math"],
        efficiency="good",
        tier=0,
        tier_name="Codeforces 800",
    )

    assert db.get_tag_weakness_data("codeforces")[0]["poor_ratio"] == 0.0


def test_get_tag_weakness_data_codeforces_counts_every_round(at_time):
    """CF 는 /api/stats 처럼 전 회차를 센다. 모집단이 갈리면 통계 화면과 추천의 poor 비율이 달라진다."""
    at_time("2024-01-01T00:00:00")
    _add_review(
        problem_id=0,
        problem_reference="4A",
        platform="codeforces",
        tags=["dp"],
        efficiency="poor",
        tier=0,
        tier_name="Codeforces 800",
    )
    at_time("2024-01-02T00:00:00")
    _add_review(
        problem_id=0,
        problem_reference="4A",
        platform="codeforces",
        tags=["dp"],
        efficiency="good",
        tier=0,
        tier_name="Codeforces 800",
    )

    assert db.get_tag_weakness_data("codeforces")[0]["poor_ratio"] == 0.5


def test_get_tag_statistics_rebuild_tag_missing_from_reviews_deleted(at_time):
    at_time("2024-01-01T00:00:00")
    _add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 0, "total_count": 1}]

    with open_session(commit=True) as session:
        session.query(db.tables.Review).delete()
    db.reset_tag_statistics_cooldown()
    assert db.get_tag_statistics() == []


def test_get_tag_weakness_data_boj_counts_first_judged_round_only(at_time):
    """BOJ 는 통계 화면처럼 문제당 첫 판정 회차만 센다. 대기 회차는 판정이 없어 건너뛴다."""
    at_time("2024-01-01T00:00:00")
    _add_review(problem_id=6000, problem_reference="6000", tags=["dp"], efficiency=PENDING_EFFICIENCY)
    at_time("2024-01-02T00:00:00")
    _add_review(problem_id=6000, problem_reference="6000", tags=["dp"], efficiency="poor")
    at_time("2024-01-03T00:00:00")
    _add_review(problem_id=6000, problem_reference="6000", tags=["dp"], efficiency="good")

    assert db.get_tag_weakness_data("boj")[0]["poor_ratio"] == 1.0


def test_get_tag_weakness_data_emptied_tag_statistics_table_keeps_ratio(at_time):
    at_time("2024-01-01T00:00:00")
    _add_review(problem_id=7000, problem_reference="7000", tags=["greedy"], efficiency="poor")
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_weakness_data("boj")[0]["poor_ratio"] == 1.0


def test_get_tag_weakness_data_problem_in_reviews_and_imports_counted_once(at_time):
    at_time("2024-01-01T00:00:00")
    _add_review(problem_id=9000, problem_reference="9000", tags=["dp"], efficiency="poor")
    db.save_solved_problem(
        9000,
        "t",
        1,
        ["dp"],
        code="x",
        language="Python 3",
        platform="boj",
        problem_reference="9000",
        tier_name="Bronze V",
    )
    at_time("2024-01-02T00:00:00")
    _add_review(problem_id=9001, problem_reference="9001", tags=["dp"], efficiency="good")

    assert db.get_tag_weakness_data("boj")[0]["solve_count"] == 2
