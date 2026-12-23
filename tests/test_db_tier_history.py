"""성장 곡선(`get_tier_history`)과 CF 추천 난이도(`get_average_codeforces_rating`)의 집계 규칙."""

import db


def _save(problem_id, reference, platform="boj", **overrides):
    arguments = {
        "problem_id": problem_id,
        "title": f"문제 {problem_id}",
        "tier": 10,
        "tags": ["구현"],
        "code": "print(1)",
        "feedback": "",
        "efficiency": "good",
        "platform": platform,
        "problem_reference": reference,
        "tier_name": "Silver I",
        "language": "Python 3",
    }
    arguments.update(overrides)
    db.save_review(**arguments)


def test_get_tier_history_resubmitted_problem_keeps_first_date(at_time):
    """마지막 회차를 남기면 재제출이 그 점을 오늘로 옮겨 이미 지나간 구간의 곡선이 소급해서 바뀐다."""
    at_time("2026-01-01T10:00:00")
    _save(1000, "1000")
    at_time("2026-08-01T10:00:00")
    _save(1000, "1000")

    rows = db.get_tier_history("boj")

    assert len(rows) == 1
    assert rows[0]["created_at"] == "2026-01-01T10:00:00+00:00"


def test_get_tier_history_other_platforms_and_unrated_excluded():
    """LeetCode 의 tier 1~3 은 BOJ 브론즈와 겹친다. 플랫폼으로 거르지 않으면 BOJ 곡선에 섞인다."""
    _save(1, "two-sum", platform="leetcode", tier=2, tier_name="Medium")
    _save(9999, "9999", tier=0, tier_name="Unrated")
    _save(1000, "1000")

    rows = db.get_tier_history("boj")

    assert len(rows) == 1
    assert rows[0]["problem_reference"] == "1000"


def test_get_tier_history_codeforces_reads_rating_from_label():
    """CF 행의 tier 는 항상 0 이다. 레이팅은 라벨에만 있고, 레이팅 없는 문제는 곡선에서 빠진다."""
    _save(0, "4A", platform="codeforces", tier=0, tier_name="Codeforces 800")
    _save(0, "9999Z", platform="codeforces", tier=0, tier_name="Codeforces Unrated")

    rows = db.get_tier_history("codeforces")

    assert [(row["problem_reference"], row["level"]) for row in rows] == [("4A", 800)]


def test_get_average_codeforces_rating_resubmitted_problem_uses_latest_rating(at_time):
    at_time("2026-01-01T10:00:00")
    _save(0, "1A", platform="codeforces", tier=0, tier_name="Codeforces 800")
    at_time("2026-02-01T10:00:00")
    _save(0, "1A", platform="codeforces", tier=0, tier_name="Codeforces 2000")
    at_time("2026-03-01T10:00:00")
    _save(0, "2B", platform="codeforces", tier=0, tier_name="Codeforces 1000")

    assert db.get_average_codeforces_rating() == 1500.0
