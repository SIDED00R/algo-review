"""db.reviews 의 덮어쓰기(대기 회차 채우기)와 집계(평균 난이도, 태그 통계 재계산, 취약 태그 데이터)."""

import db
import db.tables
from db.connection import open_session


def _get_latest_id(problem_reference, platform="boj"):
    """호출부(routes/rereview.py)가 집는 회차 — 목록의 첫 행이 최신이다."""
    return db.get_reviews_by_problem(platform, problem_reference)[0]["id"]


def add_review(**overrides):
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


def add_reviews_of_distinct_problems(count, **overrides):
    """problem_id 가 0 부터 count-1 인 문제를 하나씩 리뷰한다."""
    for problem_id in range(count):
        add_review(problem_id=problem_id, problem_reference=str(problem_id), **overrides)


def test_get_average_tier_resubmitted_problem_uses_latest_tier(at_time):
    at_time("2024-01-01T00:00:00")
    add_review(problem_id=1, problem_reference="1", tier=10)
    at_time("2024-01-02T00:00:00")
    add_review(problem_id=1, problem_reference="1", tier=30)
    assert db.get_average_tier() == 30.0


def test_get_average_tier_over_30_problems_averages_latest_30(at_time):
    at_time("2024-01-01T00:00:00")
    add_review(problem_id=999, problem_reference="999", tier=5000)
    at_time("2024-02-01T00:00:00")
    add_reviews_of_distinct_problems(30, tier=10)
    assert db.get_average_tier() == 10.0


def test_get_average_tier_codeforces_rows_excluded():
    """모집단은 tier 값이 아니라 플랫폼으로 거른다. CF 행에 실제 티어가 붙어도 섞이지 않는다."""
    add_review(problem_id=1, problem_reference="1", tier=10)
    add_review(problem_id=0, platform="codeforces", problem_reference="4A", tier=30, tier_name="Codeforces 2400")
    assert db.get_average_tier() == 10.0


def test_update_pending_review_pending_round_filled_in_place():
    add_review(
        problem_id=1,
        problem_reference="1",
        tags=["dp"],
        efficiency=db.PENDING_EFFICIENCY,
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


def test_update_pending_review_reviewed_round_returns_false_and_keeps_row():
    add_review(problem_id=1, problem_reference="1", efficiency="good")
    assert db.update_pending_review("boj", "1", {"efficiency": "ok"}, review_id=_get_latest_id("1")) is False
    assert db.get_reviews_by_problem("boj", "1")[0]["efficiency"] == "good"


def test_get_platform_tag_statistics_pending_round_excluded():
    add_review(
        problem_id=1,
        platform="codeforces",
        problem_reference="1A",
        tags=["math"],
        efficiency=db.PENDING_EFFICIENCY,
        tier_name="Codeforces 800",
    )
    assert db.get_platform_tag_statistics("codeforces") == []


def test_get_tag_weakness_data_codeforces_pending_round_counted_as_solved_only():
    add_review(
        problem_id=1,
        platform="codeforces",
        problem_reference="1A",
        tags=["math"],
        efficiency="good",
        tier_name="Codeforces 800",
    )
    add_review(
        problem_id=2,
        platform="codeforces",
        problem_reference="2B",
        tags=["math"],
        efficiency=db.PENDING_EFFICIENCY,
        tier_name="Codeforces 900",
    )
    row = db.get_tag_weakness_data("codeforces")[0]
    assert row["solve_count"] == 2  # 푼 문제 수에는 포함된다
    assert row["poor_ratio"] == 0.0  # 판정 비율에는 섞이지 않는다


# ── LLM 이 null 을 준 필드 ──
#
# `.get(key, default)` 는 키가 있고 값이 None 이면 default 를 적용하지 않는다.
# 저장 경로가 둘이라(save_review / update_pending_review) 양쪽 다 본다.

_NULL_RESULT = {
    "efficiency": "ok",
    "complexity": None,
    "space_complexity": None,
    "better_algorithm": None,
    "feedback": None,
    "strengths": None,
    "weaknesses": None,
}


def test_update_pending_review_null_string_fields_stored_as_empty():
    db.save_review(
        problem_id=1000,
        title="A+B",
        tier=1,
        tags=["math"],
        code="print(1)",
        feedback="",
        efficiency=db.PENDING_EFFICIENCY,
        problem_reference="1000",
        language="Python 3",
    )

    db.update_pending_review("boj", "1000", _NULL_RESULT, review_id=_get_latest_id("1000"))

    row = db.get_reviews_by_problem("boj", "1000")[0]
    assert row["complexity"] == ""
    assert row["space_complexity"] == ""
    assert row["feedback"] == ""
    assert row["better_algorithm"] == ""
    assert row["efficiency"] == "ok"
    assert len(db.get_reviews_by_problem("boj", "1000")) == 1  # 회차가 늘지 않는다


def test_save_review_null_string_fields_stored_as_empty():
    db.save_review(
        problem_id=2000,
        title="B",
        tier=1,
        tags=["math"],
        code="x",
        efficiency="good",
        problem_reference="2000",
        language="Python 3",
        complexity=None,
        space_complexity=None,
        better_algorithm=None,
        feedback=None,
    )

    row = db.get_reviews_by_problem("boj", "2000")[0]
    assert row["complexity"] == ""
    assert row["space_complexity"] == ""
    assert row["feedback"] == ""


def test_get_tag_statistics_emptied_table_rebuilt_from_reviews():
    add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    add_review(problem_id=2, problem_reference="2", tags=["dp"], efficiency="poor")
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 1, "total_count": 2}]
    # 표에 다시 쓴다(읽기마다 계산하는 폴백이 아니다).
    with open_session() as session:
        assert session.query(db.tables.TagStatistic).count() == 1


def test_get_tag_statistics_rebuild_resubmission_counted_once():
    """재계산 기준이 증분 집계와 같아야 재계산 전후로 숫자가 흔들리지 않는다."""
    add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="poor")  # 재제출
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 0, "total_count": 1}]


def test_get_tag_statistics_rebuild_codeforces_and_pending_rows_skipped():
    add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    add_review(
        problem_id=0,
        platform="codeforces",
        problem_reference="4A",
        tags=["dp"],
        efficiency="poor",
        tier_name="Codeforces 800",
    )
    add_review(problem_id=3, problem_reference="3", tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 0, "total_count": 1}]


def test_get_tag_statistics_rebuild_pending_first_round_counts_next_judged_round(at_time):
    """재계산 기준은 증분 집계와 같은 첫 non-pending 행이다.

    "created_at 최소 행" 을 첫 제출로 보면 그 행이 대기 행이라 문제 전체가 집계에서 빠진다.
    """
    at_time("2024-01-02T00:00:00")
    add_review(problem_id=2, problem_reference="2", tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    at_time("2024-01-03T00:00:00")
    add_review(problem_id=2, problem_reference="2", tags=["dp"], efficiency="poor")
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 0, "poor_count": 1, "total_count": 1}]


def test_get_tag_weakness_data_codeforces_ignores_boj_verdicts(at_time):
    """태그 이름이 겹쳐도(`math`·`dp`·`greedy` 등) BOJ 의 판정이 CF 추천 점수로 새면 안 된다."""
    at_time("2024-01-01T00:00:00")
    add_review(problem_id=1, problem_reference="1", tags=["math"], efficiency="poor")
    at_time("2024-01-02T00:00:00")
    add_review(
        problem_id=0,
        problem_reference="4A",
        platform="codeforces",
        tags=["math"],
        efficiency="good",
        tier=0,
        tier_name="Codeforces 800",
    )
    at_time("2024-01-03T00:00:00")
    add_review(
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
    add_review(
        problem_id=0,
        problem_reference="4A",
        platform="codeforces",
        tags=["dp"],
        efficiency="poor",
        tier=0,
        tier_name="Codeforces 800",
    )
    at_time("2024-01-02T00:00:00")
    add_review(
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
    add_review(problem_id=1, problem_reference="1", tags=["dp"], efficiency="good")
    assert db.get_tag_statistics() == [{"tag": "dp", "good_count": 1, "poor_count": 0, "total_count": 1}]

    with open_session(commit=True) as session:
        session.query(db.tables.Review).delete()
    db.reset_tag_statistics_rebuild_flag()
    assert db.get_tag_statistics() == []


def test_get_tag_weakness_data_boj_counts_first_judged_round_only(at_time):
    """BOJ 는 통계 화면처럼 문제당 첫 판정 회차만 센다. 대기 회차는 판정이 없어 건너뛴다."""
    at_time("2024-01-01T00:00:00")
    add_review(problem_id=6000, problem_reference="6000", tags=["dp"], efficiency=db.PENDING_EFFICIENCY)
    at_time("2024-01-02T00:00:00")
    add_review(problem_id=6000, problem_reference="6000", tags=["dp"], efficiency="poor")
    at_time("2024-01-03T00:00:00")
    add_review(problem_id=6000, problem_reference="6000", tags=["dp"], efficiency="good")

    assert db.get_tag_weakness_data("boj")[0]["poor_ratio"] == 1.0


def test_get_tag_weakness_data_emptied_tag_statistics_table_keeps_ratio(at_time):
    """poor 비율은 tag_stats 를 읽지 않고 reviews 에서 센다.

    그 표의 재계산은 get_tag_statistics() 만 트리거해 추천 경로에서는 낡은 값이 남는다.
    """
    at_time("2024-01-01T00:00:00")
    add_review(problem_id=7000, problem_reference="7000", tags=["greedy"], efficiency="poor")
    with open_session(commit=True) as session:
        session.query(db.tables.TagStatistic).delete()

    assert db.get_tag_weakness_data("boj")[0]["poor_ratio"] == 1.0


def test_get_tag_weakness_data_problem_in_reviews_and_imports_counted_once(at_time):
    """solve_count 는 회차가 아니라 문제 수다. 부풀면 많이 고쳐 쓴 태그가 덜 취약해 보인다."""
    at_time("2024-01-01T00:00:00")
    add_review(problem_id=9000, problem_reference="9000", tags=["dp"], efficiency="poor")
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
    add_review(problem_id=9001, problem_reference="9001", tags=["dp"], efficiency="good")

    assert db.get_tag_weakness_data("boj")[0]["solve_count"] == 2
