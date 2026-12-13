"""추천 후보(핵심 태그 집계)와 문제 고르기, 추천 난이도 범위."""

import pytest

import db
import problem_pool
import recommender
from clients import solved_ac


def _boj_solved(problem_id, tier, tags):
    db.save_solved_problem(problem_id=problem_id, title=f"p{problem_id}", tier=tier, tags=tags, platform="boj")


def _leetcode_review(slug, tags, efficiency):
    db.save_review(
        problem_id=0,
        title=slug,
        tier=2,
        tags=tags,
        code="c",
        feedback="",
        efficiency=efficiency,
        platform="leetcode",
        problem_reference=slug,
        tier_name="LeetCode Medium",
    )


def _boj(problem_id, tier):
    return {"id": problem_id, "title": f"p{problem_id}", "tier": tier, "tier_name": "x"}


def _candidate(key):
    return {
        "tag": key,
        "search_tag": key,
        "solve_count": 0,
        "last_solved_at": "",
        "poor_ratio": 0.0,
        "days_since": 365,
        "weakness_score": 1.0,
    }


def _search_by_group(monkeypatch, problems_by_group):
    """solved.ac 태그 검색 대역 — (태그, 그룹 최소, 그룹 최대)마다 정한 문제를 돌려준다. 없는 조합은 빈 결과."""
    monkeypatch.setattr(
        problem_pool,
        "search_problems_by_tag",
        lambda tag, lo, hi, exclude_ids, min_solved: problems_by_group.get((tag, lo, hi), []),
    )


# ── 후보 ──


def test_weak_core_tags_tag_catalog_blocked_matches_stored_names_exactly(monkeypatch):
    """저장된 태그 이름을 핵심 태그 이름과 직접 대조한다 — solved.ac /tags 가 막혀도 기록을 잃지 않는다.
    이름이 비슷한 다른 태그('트리DP', '유향 MST')는 핵심 태그로 세지 않고, 핵심 태그가 아닌 태그는 후보가 아니다."""

    def _blocked(*args, **kwargs):
        raise solved_ac.requests.ConnectionError("blocked")

    monkeypatch.setattr(solved_ac.requests, "get", _blocked)
    _boj_solved(1, 10, ["수학"])
    _boj_solved(2, 10, ["트리DP", "유향 MST"])

    candidates = recommender.weak_core_tags("boj", 10.0)

    assert len(candidates) == 30
    assert (candidates[-1]["search_tag"], candidates[-1]["solve_count"]) == ("math", 1)
    assert candidates[-2]["solve_count"] == 0


def test_weak_core_tags_solve_below_level_floor_not_counted():
    """평균 티어 10 이면 7 이상만 센다 — 쉬운 문제 풀이는 지금 수준의 실력으로 보지 않는다."""
    _boj_solved(1, 6, ["구현"])
    _boj_solved(2, 7, ["다이나믹 프로그래밍"])

    candidates = recommender.weak_core_tags("boj", 10.0)

    assert (candidates[-2]["search_tag"], candidates[-2]["solve_count"]) == ("impl", 0)
    assert (candidates[-1]["search_tag"], candidates[-1]["solve_count"]) == ("dp", 1)


def test_weak_core_tags_leetcode_old_and_new_tag_names_counted_as_one_tag():
    """LC 태그 이름이 바뀌어(Graph → Graph Theory) 기록에 둘 다 있다. 옛 이름만 있는 기록도 같은 태그로 세고,
    한 행의 두 이름은 판정 1건이며, 리뷰와 가져온 기록에 같은 문제가 있으면 한 문제다."""
    _leetcode_review("p0", ["Graph", "Graph Theory"], "poor")
    _leetcode_review("p1", ["Graph Theory"], "good")
    db.save_solved_problem(
        problem_id=0, title="p1", tier=2, tags=["Graph"], platform="leetcode", problem_reference="p1"
    )
    db.save_solved_problem(
        problem_id=0, title="p2", tier=2, tags=["Graph"], platform="leetcode", problem_reference="p2"
    )

    candidates = recommender.weak_core_tags("leetcode", 2.0)

    last = candidates[-1]
    assert (last["search_tag"], last["solve_count"], last["poor_ratio"]) == ("graph", 3, 0.5)


# ── 고르기 ──


def test_get_recommendations_tags_without_unsolved_problems_skipped_until_three_filled(monkeypatch):
    _search_by_group(
        monkeypatch,
        {
            ("b", 6, 10): [_boj(20, 10)],
            ("b", 11, 15): [_boj(21, 14)],
            ("d", 6, 10): [_boj(40, 9)],
            ("e", 11, 15): [_boj(50, 13)],
            ("f", 6, 10): [_boj(60, 9)],
        },
    )
    candidates = [_candidate("a"), _candidate("b"), _candidate("c"), _candidate("d"), _candidate("e"), _candidate("f")]

    recommendations = recommender.get_recommendations(candidates, "boj", (9, 12, 13, 15), average=10)

    assert len(recommendations) == 3
    assert (recommendations[0]["tag"], recommendations[1]["tag"], recommendations[2]["tag"]) == ("b", "d", "e")


def test_get_recommendations_only_seventh_tag_has_problems_returns_empty(monkeypatch):
    _search_by_group(monkeypatch, {("g", 6, 10): [_boj(70, 10)]})
    candidates = [
        _candidate("a"),
        _candidate("b"),
        _candidate("c"),
        _candidate("d"),
        _candidate("e"),
        _candidate("f"),
        _candidate("g"),
    ]

    assert recommender.get_recommendations(candidates, "boj", (9, 12, 13, 15), average=10) == []


def test_get_recommendations_solved_and_excluded_problems_skipped_one_easy_two_hard(monkeypatch):
    _search_by_group(
        monkeypatch,
        {
            ("dp", 6, 10): [_boj(1, 9), _boj(2, 10)],
            ("dp", 11, 15): [_boj(3, 13), _boj(4, 14), _boj(5, 15)],
        },
    )
    _boj_solved(1, 9, ["x"])

    recommendations = recommender.get_recommendations([_candidate("dp")], "boj", (9, 12, 13, 15), {3}, average=10)

    assert recommendations[0]["problems"] == [_boj(2, 10), _boj(4, 14), _boj(5, 15)]


def test_get_recommendations_problem_shared_by_two_tags_recommended_once(monkeypatch):
    """태그가 여럿인 인기 문제는 두 태그의 풀 맨 앞에 같이 있다 — 앞 태그에서 고른 문제는 뒤 태그에서 뺀다."""
    _search_by_group(
        monkeypatch,
        {
            ("greedy", 6, 10): [_boj(1, 10), _boj(4, 10)],
            ("greedy", 11, 15): [_boj(2, 13), _boj(3, 14), _boj(5, 15)],
            ("dp", 6, 10): [_boj(1, 10), _boj(6, 9)],
            ("dp", 11, 15): [_boj(2, 13), _boj(3, 14), _boj(7, 13)],
        },
    )

    recommendations = recommender.get_recommendations(
        [_candidate("greedy"), _candidate("dp")], "boj", (9, 12, 13, 15), average=10
    )

    assert recommendations[0]["problems"] == [_boj(1, 10), _boj(2, 13), _boj(3, 14)]
    assert recommendations[1]["problems"] == [_boj(6, 9), _boj(7, 13)]


def test_get_recommendations_problem_cached_in_two_tier_groups_picked_once(monkeypatch):
    """백준 풀은 인접 그룹 캐시를 이어 붙인다 — 티어가 바뀐 문제(100: 15 → 16)가 두 그룹에 다 있을 수 있다."""
    _search_by_group(
        monkeypatch,
        {
            ("dp", 11, 15): [_boj(90, 14), _boj(100, 15)],
            ("dp", 16, 20): [_boj(100, 16), _boj(101, 16), _boj(102, 17)],
        },
    )

    recommendations = recommender.get_recommendations([_candidate("dp")], "boj", (11, 14, 15, 17), average=12)

    assert recommendations[0]["problems"] == [_boj(90, 14), _boj(100, 15), _boj(101, 16)]


# ── 범위 ──


def test_bands_no_range_spans_one_below_to_five_above_average():
    assert recommender.bands("boj", 10.0) == (9, 12, 13, 15)


@pytest.mark.parametrize(
    "lo, hi, expected",
    [
        (11, 20, (11, 15, 16, 20)),
        (16, 16, (16, 16, 16, 16)),
    ],
)
def test_bands_chosen_range_split_into_lower_and_upper_halves(lo, hi, expected):
    assert recommender.bands("boj", 10.0, lo, hi) == expected


@pytest.mark.parametrize(
    "lo, hi, expected",
    [
        (7, None, (7, 11, 12, 15)),  # 자동 끝(15)이 이미 폭 6 이상이다
        (11, None, (11, 14, 15, 17)),  # 자동 끝(15)이면 폭 4 라 6 으로 넓힌다
        (28, None, (28, 29, 30, 30)),  # 루비 I(30)에서 멈춘다
        (None, 9, (3, 6, 7, 9)),
        (None, 5, (1, 3, 4, 5)),  # 브론즈 V(1)에서 멈춘다
    ],
)
def test_bands_one_end_chosen_other_end_automatic_and_at_least_auto_width(lo, hi, expected):
    """평균 10 의 자동 범위는 9~15(폭 6)다. 주지 않은 끝은 자동 끝을 쓰되 폭이 6 보다 좁아지면 넓힌다."""
    assert recommender.bands("boj", 10.0, lo, hi) == expected
