"""테마별 문제 — 그룹 단위 문제 풀(problem_pool)과 테마 합치기(themes.merge_theme_problems)."""

from sqlalchemy import update

import problem_pool
import themes
from clients import ProblemSearchError
from db.connection import open_session
from db.tables import ApiCache


def _build_boj_problem(problem_id, tier):
    return {"id": problem_id, "title": f"p{problem_id}", "tier": tier, "tier_name": "x"}


def _build_picked_problem(problem_id, tier, theme_ids):
    return {**_build_boj_problem(problem_id, tier), "themes": theme_ids}


def _raise_search_error(*args, **kwargs):
    raise ProblemSearchError("down")


def _expire_cache():
    with open_session(commit=True) as session:
        session.execute(update(ApiCache).values(updated_at="2000-01-01T00:00:00+00:00"))


# ── problem_pool ──


def test_get_groups_in_range_range_straddling_group_boundary_includes_both_groups():
    assert problem_pool.get_groups_in_range("boj", 5, 6) == [(1, 5), (6, 10)]


def test_get_group_search_fails_after_expiry_returns_stale_pool_without_saving(monkeypatch):
    """실패까지 저장하면 updated_at 이 갱신돼 TTL 동안 재시도가 멈춘다."""
    monkeypatch.setattr(problem_pool, "search_problems_by_tag", lambda *args, **kwargs: [_build_boj_problem(7, 6)])
    problem_pool.get_group("boj", "dp", (6, 10))
    _expire_cache()
    monkeypatch.setattr(problem_pool, "search_problems_by_tag", _raise_search_error)

    assert problem_pool.get_group("boj", "dp", (6, 10)) == [_build_boj_problem(7, 6)]
    assert problem_pool.is_group_fresh("boj", "dp", (6, 10)) is False


def test_cap_per_difficulty_crowded_rating_keeps_other_ratings():
    """풀은 난이도별 상한으로 담는다 — 한 레이팅이 풀이 수 상위를 채워도 다른 레이팅이 남는다."""
    problems = [
        {"id": "1A", "rating": 800},
        {"id": "2A", "rating": 800},
        {"id": "3A", "rating": 800},
        {"id": "9B", "rating": 3400},
    ]

    assert problem_pool.cap_per_difficulty(problems, "rating", 2) == [
        {"id": "1A", "rating": 800},
        {"id": "2A", "rating": 800},
        {"id": "9B", "rating": 3400},
    ]


# ── themes.merge_theme_problems ──


def test_merge_theme_problems_two_levels_lists_lower_level_first_and_shared_problem_once():
    pools = [
        ("dp", [_build_boj_problem(1, 11), _build_boj_problem(2, 11), _build_boj_problem(3, 12)]),
        ("greedy", [_build_boj_problem(2, 11), _build_boj_problem(4, 11)]),
    ]

    assert themes.merge_theme_problems("boj", pools, solved=set()) == [
        _build_picked_problem(1, 11, ["dp"]),
        _build_picked_problem(2, 11, ["dp", "greedy"]),
        _build_picked_problem(4, 11, ["greedy"]),
        _build_picked_problem(3, 12, ["dp"]),
    ]


def test_merge_theme_problems_three_themes_at_one_level_each_gets_a_seat_before_level_cap():
    """같은 난이도 상한(4)을 첫 테마가 다 차지하지 않는다 — 테마를 돌아가며 하나씩 담는다."""
    pools = [
        ("a", [_build_boj_problem(10, 11), _build_boj_problem(11, 11)]),
        ("b", [_build_boj_problem(20, 11), _build_boj_problem(21, 11)]),
        ("c", [_build_boj_problem(30, 11), _build_boj_problem(31, 11)]),
    ]

    assert themes.merge_theme_problems("boj", pools, solved=set()) == [
        _build_picked_problem(10, 11, ["a"]),
        _build_picked_problem(20, 11, ["b"]),
        _build_picked_problem(30, 11, ["c"]),
        _build_picked_problem(11, 11, ["a"]),
    ]


def test_merge_theme_problems_problem_beyond_later_theme_cut_still_lists_that_theme():
    """소속은 자르기 전 풀에서 모은다 — 뒤 테마의 상위 2개 밖이어도 그 테마에 속한다."""
    pools = [
        ("dp", [_build_boj_problem(2839, 7), _build_boj_problem(1, 7)]),
        ("greedy", [_build_boj_problem(10, 7), _build_boj_problem(11, 7), _build_boj_problem(2839, 7)]),
    ]

    assert themes.merge_theme_problems("boj", pools, solved=set()) == [
        _build_picked_problem(2839, 7, ["dp", "greedy"]),
        _build_picked_problem(10, 7, ["greedy"]),
        _build_picked_problem(1, 7, ["dp"]),
        _build_picked_problem(11, 7, ["greedy"]),
    ]


def test_merge_theme_problems_more_themes_than_level_cap_rotates_left_out_theme():
    """난이도마다 첫 테마를 한 칸씩 돌린다 — 테마가 상한(4)보다 많아도 다섯째 테마가 어딘가에는 나온다."""
    pools = [
        ("a", [_build_boj_problem(30, 3), _build_boj_problem(40, 4)]),
        ("b", [_build_boj_problem(31, 3), _build_boj_problem(41, 4)]),
        ("c", [_build_boj_problem(32, 3), _build_boj_problem(42, 4)]),
        ("d", [_build_boj_problem(33, 3), _build_boj_problem(43, 4)]),
        ("e", [_build_boj_problem(34, 3), _build_boj_problem(44, 4)]),
    ]

    assert themes.merge_theme_problems("boj", pools, solved=set()) == [
        _build_picked_problem(30, 3, ["a"]),
        _build_picked_problem(31, 3, ["b"]),
        _build_picked_problem(32, 3, ["c"]),
        _build_picked_problem(33, 3, ["d"]),
        _build_picked_problem(41, 4, ["b"]),
        _build_picked_problem(42, 4, ["c"]),
        _build_picked_problem(43, 4, ["d"]),
        _build_picked_problem(44, 4, ["e"]),
    ]


def test_merge_theme_problems_solved_problem_dropped_before_theme_cap():
    pools = [("dp", [_build_boj_problem(1, 11), _build_boj_problem(2, 11), _build_boj_problem(3, 11)])]

    assert themes.merge_theme_problems("boj", pools, solved={1}) == [
        _build_picked_problem(2, 11, ["dp"]),
        _build_picked_problem(3, 11, ["dp"]),
    ]
