"""테마별 문제 — 그룹 단위 문제 풀(problem_pool), 테마 합집합·범위(themes), 엔드포인트, 예열."""
import pytest

import db
import problem_pool
import themes
from clients import ProblemSearchError


@pytest.fixture(autouse=True)
def _forget_search_failures():
    """검색 실패 메모는 프로세스 전역이다 — 앞 테스트의 실패가 뒤 테스트의 검색을 막지 않게 비운다."""
    problem_pool._failed_at.clear()
    yield
    problem_pool._failed_at.clear()


def _boj(pid, tier):
    return {"id": pid, "title": f"p{pid}", "tier": tier, "tier_name": "x"}


def _record_boj_search(monkeypatch, result=lambda lo, hi: []):
    calls = []

    def _search(tag, lo, hi, exclude_ids, min_solved=1000):
        calls.append((tag, lo, hi, min_solved))
        return result(lo, hi)

    monkeypatch.setattr(problem_pool, "search_problems_by_tag", _search)
    return calls


# ── problem_pool ──

def test_pool_searches_only_the_groups_the_range_touches(monkeypatch):
    calls = _record_boj_search(monkeypatch)
    problem_pool.get_pool("boj", "dp", 12, 17)
    assert [(lo, hi) for _, lo, hi, _ in calls] == [(11, 15), (16, 20)]


def test_high_tier_groups_search_with_a_lower_solved_floor(monkeypatch):
    """1000명 하한이면 플래 이상은 후보가 몇 개뿐이다 — 그룹마다 하한을 낮춘다."""
    calls = _record_boj_search(monkeypatch)
    problem_pool.get_pool("boj", "greedy", 1, 30)
    assert [min_solved for *_, min_solved in calls] == [1000, 1000, 1000, 200, 100, 30]


def test_groups_touching_a_boundary_are_both_included():
    """최소·최대가 그룹 경계를 사이에 두면 양쪽 그룹을 다 본다."""
    assert problem_pool.groups_in_range("boj", 5, 6) == [(1, 5), (6, 10)]
    assert problem_pool.groups_in_range("boj", 15, 16) == [(11, 15), (16, 20)]


def test_every_selectable_level_has_a_group():
    """고를 수 있는 난이도(themes.LEVEL_LIMITS)와 그룹 표는 따로 정의돼 있다 — 빈틈이 생기면 그 난이도는 늘 실패로 보인다."""
    for platform, (lo, hi) in themes.LEVEL_LIMITS.items():
        step = 100 if platform == "codeforces" else 1
        for level in range(lo, hi + 1, step):
            assert problem_pool.groups_in_range(platform, level, level), (platform, level)


def test_single_level_range_still_finds_its_group(monkeypatch):
    """최소 = 최대(LeetCode Easy 만 등)도 그 난이도를 담은 그룹을 가져온다 — 못 찾으면 '불러오지 못했습니다'가 뜬다."""
    monkeypatch.setattr(problem_pool, "search_lc_problems_by_tag",
                        lambda tag, lo, hi, exclude: [{"id": "a", "title": "t", "tier": 1, "tier_name": "Easy"}])
    pool = problem_pool.get_pool("leetcode", "database", 1, 1)
    assert pool is not None and [p["id"] for p in pool] == ["a"]


def test_pool_keeps_only_the_requested_levels(monkeypatch):
    _record_boj_search(monkeypatch, lambda lo, hi: [_boj(100 + t, t) for t in range(lo, hi + 1)])
    assert [p["tier"] for p in problem_pool.get_pool("boj", "dp", 12, 13)] == [12, 13]


def test_cached_group_is_not_searched_again(monkeypatch):
    calls = _record_boj_search(monkeypatch, lambda lo, hi: [_boj(1, lo)])
    problem_pool.get_pool("boj", "dp", 1, 5)
    problem_pool.get_pool("boj", "dp", 1, 5)
    assert len(calls) == 1


def test_empty_search_result_is_cached_as_a_real_answer(monkeypatch):
    """검색이 성공해 0개면 '이 그룹엔 문제가 없다'는 결과다 — 실패로 보고 매번 다시 검색하면 안 된다."""
    calls = _record_boj_search(monkeypatch)
    assert problem_pool.get_group("boj", "euler", (26, 30)) == []
    assert problem_pool.get_group("boj", "euler", (26, 30)) == []
    assert len(calls) == 1


def test_failed_search_falls_back_to_stale_cache_without_saving(monkeypatch):
    """실패까지 저장하면 updated_at 이 갱신돼 TTL 내내 재시도가 멈춘다."""
    _record_boj_search(monkeypatch, lambda lo, hi: [_boj(7, lo)])
    problem_pool.get_group("boj", "dp", (6, 10))

    def _fail(*a, **k):
        raise ProblemSearchError("down")

    writes = []
    monkeypatch.setattr(problem_pool, "search_problems_by_tag", _fail)
    monkeypatch.setattr(db, "cache_get", lambda k, max_age_sec: None)   # 신선한 캐시가 만료됐다고 친다
    monkeypatch.setattr(db, "cache_set", lambda k, v: writes.append(k))
    assert problem_pool.get_group("boj", "dp", (6, 10)) == [_boj(7, 6)]
    assert writes == []


def test_pool_is_none_only_when_every_group_failed(monkeypatch):
    def _search(tag, lo, hi, exclude_ids, min_solved=1000):
        if lo == 16:
            raise ProblemSearchError("down")
        return [_boj(lo, lo)]

    monkeypatch.setattr(problem_pool, "search_problems_by_tag", _search)
    assert [p["id"] for p in problem_pool.get_pool("boj", "dp", 11, 20)] == [11]
    assert problem_pool.get_pool("boj", "dp", 16, 20) is None


def test_after_a_failure_the_platform_is_not_searched_until_the_backoff_ends(monkeypatch):
    """장애 중 테마 여러 개 요청이 그룹마다 타임아웃을 기다리지 않는다 — 첫 실패 뒤로는 만료 캐시로 답한다."""
    calls = []

    def _fail(tag, lo, hi, exclude_ids, min_solved=1000):
        calls.append((tag, lo))
        raise ProblemSearchError("timeout")

    monkeypatch.setattr(problem_pool, "search_problems_by_tag", _fail)
    assert problem_pool.get_pool("boj", "dp", 1, 30) is None
    assert problem_pool.get_pool("boj", "greedy", 1, 30) is None
    assert calls == [("dp", 1)]

    # 메모 시간이 지나면 다시 검색한다.
    problem_pool._failed_at["boj"] -= problem_pool.FAILURE_BACKOFF_SEC
    problem_pool.get_group("boj", "greedy", (1, 5))
    assert calls == [("dp", 1), ("greedy", 1)]


def test_cf_pool_keeps_other_ratings_beyond_a_crowded_top(monkeypatch):
    """풀은 레이팅별 상한으로 담는다 — 한 레이팅이 풀이 수 상위를 채워도 다른 레이팅이 남는다."""
    cap = problem_pool.POOL_PER_DIFFICULTY
    crowded = [{"id": f"{i}A", "title": "t", "rating": 800} for i in range(cap + 10)]
    other = [{"id": "99B", "title": "t", "rating": 3400}]
    monkeypatch.setattr(problem_pool, "search_cf_problems_by_tag", lambda *a, **k: crowded + other)
    pool = problem_pool.get_pool("codeforces", "dp", 800, 3500)
    assert [p["id"] for p in pool] == [f"{i}A" for i in range(cap)] + ["99B"]


# ── themes: 합집합·상한·범위 ──

def test_union_lists_a_shared_problem_once_with_both_themes():
    pools = [("dp", [_boj(1, 11), _boj(2, 11), _boj(3, 12)]),
             ("greedy", [_boj(2, 11), _boj(4, 11)])]
    merged = themes.merge_theme_problems("boj", pools, solved=set())
    assert [p["id"] for p in merged] == [1, 2, 4, 3]
    assert next(p for p in merged if p["id"] == 2)["themes"] == ["dp", "greedy"]


def test_each_theme_gets_a_seat_at_a_level_before_the_first_theme_fills_it():
    """같은 난이도 상한(4)을 첫 테마가 다 차지하지 않는다 — 테마마다 첫 번째 문제부터 담는다."""
    pools = [(name, [_boj(base + i, 11) for i in range(2)]) for name, base in (("a", 10), ("b", 20), ("c", 30))]
    merged = themes.merge_theme_problems("boj", pools, solved=set())
    assert [p["id"] for p in merged] == [10, 20, 30, 11]


def test_a_problem_shared_with_a_later_theme_does_not_cost_that_theme_its_seat():
    """앞 테마의 2순위가 뒤 테마의 1순위와 같아도, 뒤 테마는 1바퀴에서 자기 몫을 받는다."""
    pools = [("a", [_boj(1, 11), _boj(2, 11)]), ("b", [_boj(3, 11), _boj(4, 11)]),
             ("c", [_boj(4, 11), _boj(5, 11)]), ("d", [_boj(6, 11), _boj(7, 11)])]
    merged = themes.merge_theme_problems("boj", pools, solved=set())
    assert [(p["id"], p["themes"]) for p in merged] == [(1, ["a"]), (3, ["b"]), (4, ["b", "c"]), (6, ["d"])]


def test_problem_already_taken_by_one_theme_does_not_count_toward_another():
    """두 테마의 상위가 같으면, 뒤 테마는 그다음 문제로 자리를 채운다(graphs·dfs 실버 II 실측 모양)."""
    shared = [_boj(1260, 9), _boj(1012, 9), _boj(11724, 9), _boj(11725, 9)]
    merged = themes.merge_theme_problems("boj", [("graphs", shared), ("dfs", shared)], solved=set())
    assert [p["id"] for p in merged] == [1260, 1012, 11724, 11725]
    assert all(p["themes"] == ["graphs", "dfs"] for p in merged)


def test_themes_lists_every_theme_whose_pool_has_the_problem():
    """소속은 자르기 전 풀에서 모은다 — 뒤 테마의 상위 2개 밖이어도 그 테마에 속한다."""
    pools = [("dp", [_boj(2839, 7), _boj(1, 7)]), ("greedy", [_boj(10, 7), _boj(11, 7), _boj(2839, 7)])]
    merged = themes.merge_theme_problems("boj", pools, solved=set())
    assert next(p for p in merged if p["id"] == 2839)["themes"] == ["dp", "greedy"]


def test_a_problem_repeated_inside_one_pool_is_counted_once():
    """인접 그룹 캐시가 경계를 넘은 문제를 둘 다 담고 있어도 테마가 두 번 적히거나 자리를 헛쓰지 않는다."""
    pool = [_boj(100, 20), _boj(100, 21), _boj(101, 21), _boj(102, 21)]
    merged = themes.merge_theme_problems("boj", [("dp", pool)], solved=set())
    assert [(p["id"], p["themes"]) for p in merged] == [(100, ["dp"]), (101, ["dp"]), (102, ["dp"])]


def test_more_themes_than_seats_rotate_who_is_left_out():
    """난이도마다 첫 테마를 돌리므로, 테마가 상한(4)보다 많아도 다섯째 테마가 어딘가에는 나온다."""
    names = ["dp", "greedy", "graphs", "brute-force", "math"]
    pools = [(name, [_boj(1000 * (i + 1) + tier * 10 + k, tier) for tier in range(3, 21) for k in range(3)])
             for i, name in enumerate(names)]
    merged = themes.merge_theme_problems("boj", pools, solved=set())
    shown = {name: sum(name in p["themes"] for p in merged) for name in names}
    assert all(count > 0 for count in shown.values()), shown
    assert max(sum(p["tier"] == tier for p in merged) for tier in range(3, 21)) == 4


def test_solved_problems_are_dropped_before_the_cap():
    pools = [("dp", [_boj(1, 11), _boj(2, 11), _boj(3, 11)])]
    assert [p["id"] for p in themes.merge_theme_problems("boj", pools, solved={1})] == [2, 3]


def test_leetcode_shows_up_to_eight_per_difficulty_for_one_theme():
    pool = [{"id": f"p{i}", "title": "t", "tier": 1 + i % 3, "tier_name": "x"} for i in range(60)]
    merged = themes.merge_theme_problems("leetcode", [("sql", pool)], solved=set())
    assert sorted(p["tier"] for p in merged) == [1] * 8 + [2] * 8 + [3] * 8


def test_level_survives_a_user_who_solved_the_most_popular(monkeypatch):
    """풀은 난이도마다 여유분을 담는다 — 한 티어 상위 10개를 다 푼 사용자에게도 그 티어 문제가 남는다."""
    band = [_boj(1000 + i, 3) for i in range(30)]
    _record_boj_search(monkeypatch, lambda lo, hi: band if lo <= 3 <= hi else [])
    monkeypatch.setattr(themes, "_solved_set", lambda platform: {1000 + i for i in range(10)})
    resp = themes.build_theme_response("boj", [themes.find_theme("math")], 3, 3)
    assert [p["id"] for p in resp["problems"]] == [1010, 1011]


def test_response_errors_only_when_no_theme_pool_loaded(monkeypatch):
    monkeypatch.setattr(themes, "_solved_set", lambda platform: set())
    monkeypatch.setattr(problem_pool, "get_pool",
                        lambda platform, tag, lo, hi: None if tag == "dp" else [_boj(5, 12)])
    dp, greedy = themes.find_theme("dp"), themes.find_theme("greedy")
    assert "error" in themes.build_theme_response("boj", [dp], 11, 15)
    resp = themes.build_theme_response("boj", [dp, greedy], 11, 15)
    assert "error" not in resp and [p["id"] for p in resp["problems"]] == [5]
    assert resp["range"] == {"min": 11, "max": 15}


def test_range_defaults_limits_and_order():
    assert themes.resolve_range("boj", None, None) == themes.DEFAULT_RANGE["boj"]
    assert themes.resolve_range("boj", 16, None) == (16, themes.DEFAULT_RANGE["boj"][1])
    assert themes.resolve_range("boj", 21, 30) == (21, 30)
    for lo, hi in ((0, 5), (1, 31), (20, 11)):
        with pytest.raises(ValueError):
            themes.resolve_range("boj", lo, hi)
    with pytest.raises(ValueError):
        themes.resolve_range("codeforces", 700, 1200)


def test_theme_list_is_per_platform():
    ids = {p: [t["id"] for t in themes.get_theme_list(p)] for p in ("boj", "codeforces", "leetcode")}
    assert "sql" in ids["leetcode"]
    assert "sql" not in ids["boj"] and "sql" not in ids["codeforces"]
    assert ids["boj"] == ids["codeforces"]


# ── 엔드포인트 ──

@pytest.fixture
def themes_client(minimal_app):
    from routes import themes as themes_route
    return minimal_app(themes_route.router)


def test_problems_endpoint_merges_themes_within_the_range(themes_client, monkeypatch):
    seen = []
    monkeypatch.setattr(themes, "_solved_set", lambda platform: set())
    monkeypatch.setattr(problem_pool, "get_pool",
                        lambda platform, tag, lo, hi: seen.append((tag, lo, hi)) or [_boj(len(seen), 17)])
    resp = themes_client.get("/api/themes/problems",
                             params={"platform": "boj", "themes": "dp,greedy,dp", "min": 16, "max": 25})
    assert resp.status_code == 200
    body = resp.json()
    assert seen == [("dp", 16, 25), ("greedy", 16, 25)], "중복 테마를 두 번 조회했거나 범위를 안 넘겼다"
    assert [t["id"] for t in body["themes"]] == ["dp", "greedy"]
    assert [(p["id"], p["themes"]) for p in body["problems"]] == [(1, ["dp"]), (2, ["greedy"])]


@pytest.mark.parametrize("params, status", [
    ({"platform": "boj"}, 400),                                        # 테마 없음
    ({"platform": "boj", "themes": "dp", "min": 20, "max": 11}, 400),  # 최소 > 최대
    ({"platform": "boj", "themes": "dp", "min": 0}, 400),              # 범위 밖
    ({"platform": "boj", "themes": "dp,nope"}, 404),                   # 없는 테마
    ({"platform": "boj", "themes": "sql"}, 404),                       # SQL 은 LeetCode 뿐
    ({"platform": "atcoder", "themes": "dp"}, 400),
])
def test_problems_endpoint_rejects_bad_requests(themes_client, params, status):
    assert themes_client.get("/api/themes/problems", params=params).status_code == status


def test_theme_list_endpoint(themes_client):
    def ids(platform):
        return [t["id"] for t in themes_client.get("/api/themes", params={"platform": platform}).json()["themes"]]
    assert ids("leetcode")[-1] == "sql"
    assert "sql" not in ids("boj")
    assert themes_client.get("/api/themes", params={"platform": "atcoder"}).status_code == 400


def test_demo_endpoint_unions_demo_data_within_the_range(themes_client, monkeypatch):
    from routes import themes as themes_route
    monkeypatch.setattr(themes_route, "IS_DEMO", True)
    full = themes_client.get("/api/themes/problems",
                             params={"platform": "boj", "themes": "dp,greedy", "min": 1, "max": 30}).json()
    # 설탕 배달(2839)은 두 테마에 다 있다 — 한 번만, 두 테마로.
    assert [p["id"] for p in full["problems"]] == [2839, 1149, 1931, 1202, 2098]
    assert full["problems"][0]["themes"] == ["dp", "greedy"]
    gold = themes_client.get("/api/themes/problems",
                             params={"platform": "boj", "themes": "dp,greedy", "min": 11, "max": 15}).json()
    assert [p["id"] for p in gold["problems"]] == [1931, 1202, 2098]


# ── 예열 ──

def test_warmup_fills_only_the_default_range_groups(monkeypatch):
    import asyncio
    import warmup
    seen = []
    monkeypatch.setattr(warmup, "WARMUP_DELAY_SEC", 0)
    monkeypatch.setattr(problem_pool, "group_is_fresh",
                        lambda platform, tag, group: seen.append((platform, tag, group)) or True)
    asyncio.run(warmup.warm_theme_caches())
    boj_dp = [group for platform, tag, group in seen if (platform, tag) == ("boj", "dp")]
    assert boj_dp == [(1, 5), (6, 10), (11, 15), (16, 20)], "다이아·루비는 첫 요청이 채운다"
    assert ("leetcode", "database", (1, 3)) in seen
    assert not [s for s in seen if s[:2] in (("boj", "database"), ("codeforces", "database"))]
