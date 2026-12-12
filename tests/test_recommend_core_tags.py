"""추천 후보 = 핵심 태그, 수준 근처 집계, 문제 없는 태그 건너뛰기, 범위 지정, 추천 이유.

운영에서 백준 추천이 비던 원인(2026-12): 거의 안 푼 희귀 태그(런타임 전의 전처리 등)가 취약 1~3위가 되고,
그 태그엔 1000명 이상 푼 문제가 없어 세 태그 모두 0건이었다.
"""
import pytest

import db
import problem_pool
import recommender
from routes import recommend


def _boj_solved(problem_id, tier, tags):
    db.save_solved_problem(problem_id=problem_id, title=f"p{problem_id}", tier=tier, tags=tags, platform="boj")


def _pool_by_tag(monkeypatch, problems_by_tag):
    """problem_pool.get_pool 대역 — 태그마다 정한 문제를 [lo, hi] 로 거른다. 없는 태그는 빈 목록."""
    calls = []

    def _get_pool(platform, tag, lo, hi):
        calls.append((tag, lo, hi))
        return [p for p in problems_by_tag.get(tag, []) if lo <= p["tier"] <= hi]

    monkeypatch.setattr(problem_pool, "get_pool", _get_pool)
    return calls


def _boj(pid, tier):
    return {"id": pid, "title": f"p{pid}", "tier": tier, "tier_name": "x"}


# ── 후보 ──

def test_a_rare_tag_is_never_a_candidate_but_unsolved_core_tags_are():
    _boj_solved(1, 10, ["런타임 전의 전처리", "다이나믹 프로그래밍"])
    candidates = recommender.weak_core_tags("boj", 10.0)
    keys = [c["search_tag"] for c in candidates]
    assert set(keys) == {key for key, _ in recommender.CORE_TAGS["boj"]}, "희귀 태그는 빠지고 안 푼 핵심 태그는 들어간다"
    dp = next(c for c in candidates if c["search_tag"] == "dp")
    assert (dp["tag"], dp["solve_count"]) == ("다이나믹 프로그래밍", 1)


def test_boj_history_is_matched_without_the_tag_catalog(monkeypatch):
    """저장 이름(v4 한국어)을 핵심 태그 이름과 직접 대조한다 — solved.ac /tags 가 막혀도 풀이 기록을 잃지 않고,
    한 번도 부르지 않는다. 막힌 채로 이름→key 를 조회하면 기록이 전부 버려져 '푼 문제 없음'이 거짓으로 나간다."""
    from clients import solved_ac

    calls = []

    def _blocked(url, *a, **k):
        calls.append(url)
        raise solved_ac.requests.ConnectionError("blocked")

    monkeypatch.setattr(solved_ac.requests, "get", _blocked)
    for pid in range(1, 4):
        _boj_solved(pid, 10, ["수학", "자료 구조"])
    # 이름이 비슷한 다른 태그는 핵심 태그로 세지 않는다 — 글자만 맞추면 '트리DP' 가 dp, '유향 MST' 가 mst 가 된다.
    _boj_solved(4, 10, ["트리DP", "유향 MST"])
    by_key = {c["search_tag"]: c for c in recommender.weak_core_tags("boj", 10.0)}
    assert (by_key["math"]["solve_count"], by_key["ds"]["solve_count"]) == (3, 3)
    assert (by_key["dp"]["solve_count"], by_key["mst"]["solve_count"]) == (0, 0)
    assert calls == []


def test_many_easy_solves_do_not_make_a_tag_look_strong_at_my_level():
    """평균 실버 I(10)이면 실버 IV(7) 이상만 센다 — 브론즈 구현 문제 50개는 지금 수준의 구현 실력이 아니다."""
    for pid in range(1, 51):
        _boj_solved(pid, 2, ["구현"])
    for pid in range(100, 105):
        _boj_solved(pid, 10, ["다이나믹 프로그래밍"])
    by_key = {c["search_tag"]: c for c in recommender.weak_core_tags("boj", 10.0)}
    assert by_key["impl"]["solve_count"] == 0
    assert by_key["dp"]["solve_count"] == 5
    assert by_key["impl"]["weakness_score"] > by_key["dp"]["weakness_score"]


def test_no_history_means_no_candidates():
    assert recommender.weak_core_tags("boj", 10.0) == []


def test_codeforces_and_leetcode_match_core_tags_by_name():
    db.save_solved_problem(problem_id=0, title="t", tier=0, tags=["dp", "2-sat"], platform="codeforces",
                           problem_ref="1A")
    db.save_solved_problem(problem_id=1, title="t", tier=1, tags=["Union-Find"], platform="leetcode",
                           problem_ref="two-sum")
    # 이름이 바뀌기 전 기록(Graph → Graph Theory, Union Find → Union-Find)도 같은 태그로 센다.
    db.save_solved_problem(problem_id=2, title="t", tier=2, tags=["Graph", "Union Find"], platform="leetcode",
                           problem_ref="add-two-numbers")
    cf = {c["search_tag"]: c for c in recommender.weak_core_tags("codeforces", 1200)}
    lc = {c["search_tag"]: c for c in recommender.weak_core_tags("leetcode", 1.0)}
    assert cf["dp"]["solve_count"] == 1 and "2-sat" not in cf
    assert lc["union-find"]["solve_count"] == 2 and lc["union-find"]["tag"] == "Union-Find"
    assert lc["graph"]["solve_count"] == 1 and lc["graph"]["tag"] == "Graph Theory"


# ── 고르기 ──

def _candidates(*keys):
    return [{"tag": key, "search_tag": key, "solve_count": 0, "last_solved_at": "", "poor_ratio": 0.0,
             "days_since": 365, "weakness_score": 1.0} for key in keys]


def test_tags_without_unsolved_problems_are_skipped_until_three_are_filled(monkeypatch):
    calls = _pool_by_tag(monkeypatch, {
        "b": [_boj(20, 10), _boj(21, 14)], "d": [_boj(40, 9)], "e": [_boj(50, 13)], "f": [_boj(60, 9)],
    })
    recs = recommender.get_recommendations(_candidates("a", "b", "c", "d", "e", "f"), "boj", (9, 12, 13, 15), avg=10)
    assert [rec["tag"] for rec in recs] == ["b", "d", "e"]
    assert "f" not in {tag for tag, *_ in calls}, "세 태그를 채웠으면 더 시도하지 않는다"


def test_at_most_six_tags_are_tried(monkeypatch):
    calls = _pool_by_tag(monkeypatch, {"g": [_boj(70, 10)]})
    recs = recommender.get_recommendations(_candidates(*"abcdefg"), "boj", (9, 12, 13, 15), avg=10)
    assert recs == []
    assert {tag for tag, *_ in calls} == set("abcdef")


def test_one_easy_and_two_hard_problems_skip_solved_ones(monkeypatch):
    _pool_by_tag(monkeypatch, {"dp": [_boj(1, 9), _boj(2, 10), _boj(3, 13), _boj(4, 14), _boj(5, 15)]})
    _boj_solved(1, 9, ["x"])
    recs = recommender.get_recommendations(_candidates("dp"), "boj", (9, 12, 13, 15), {3}, avg=10)
    assert [p["id"] for p in recs[0]["problems"]] == [2, 4, 5]


def test_a_problem_with_several_tags_is_recommended_once(monkeypatch):
    """태그가 여럿인 인기 문제는 두 태그의 풀 맨 앞에 같이 있다 — 그대로 고르면 한 목록에 두 번 나온다."""
    shared = [_boj(1, 10), _boj(2, 13), _boj(3, 14)]
    _pool_by_tag(monkeypatch, {"greedy": shared + [_boj(4, 10), _boj(5, 15)], "dp": shared + [_boj(6, 9), _boj(7, 13)]})
    recs = recommender.get_recommendations(_candidates("greedy", "dp"), "boj", (9, 12, 13, 15), avg=10)
    assert [[p["id"] for p in rec["problems"]] for rec in recs] == [[1, 2, 3], [6, 7]]


def test_a_problem_cached_in_two_tier_groups_is_picked_once(monkeypatch):
    """백준 풀은 인접 그룹 캐시를 이어 붙인다 — 경계를 넘어 티어가 바뀐 문제(100: 15 → 16)가 두 그룹에 다 있으면
    hard 두 자리가 같은 문제로 찬다."""
    groups = {(11, 15): [_boj(90, 14), _boj(100, 15)], (16, 20): [_boj(100, 16), _boj(101, 16), _boj(102, 17)]}
    monkeypatch.setattr(problem_pool, "get_group", lambda platform, tag, group: groups[group])
    recs = recommender.get_recommendations(_candidates("dp"), "boj", (11, 14, 15, 17), avg=12)
    assert [p["id"] for p in recs[0]["problems"]] == [90, 100, 101]


def test_old_and_new_names_of_one_tag_are_counted_as_one():
    """LC 태그 이름이 바뀌어(Graph → Graph Theory) 기록에 둘 다 있다. 이름별로 따로 세고 합치면 같은 문제가 두 번 세지고,
    비효율 비율도 한쪽 이름의 값(100%)이 된다."""
    def review(slug, tags, efficiency):
        db.save_review(problem_id=0, title=slug, tier=2, tags=tags, code="c", feedback="", efficiency=efficiency,
                       platform="leetcode", problem_ref=slug, tier_name="LeetCode Medium")

    review("p0", ["Graph", "Graph Theory"], "poor")    # 한 행에 두 이름 — 판정 1건이다
    for i in range(1, 10):
        review(f"p{i}", ["Graph Theory"], "good")
    db.save_solved_problem(problem_id=0, title="p1", tier=2, tags=["Graph"], platform="leetcode", problem_ref="p1")
    graph = next(c for c in recommender.weak_core_tags("leetcode", 2.0) if c["search_tag"] == "graph")
    assert graph["solve_count"] == 10, "p1 은 두 이름으로 저장됐어도 한 문제다"
    assert graph["poor_ratio"] == pytest.approx(0.1)
    assert "비효율 판정 10%" in recommender.reason_text("leetcode", graph, 2.0)


def test_codeforces_cards_get_a_rating_label(monkeypatch):
    monkeypatch.setattr(problem_pool, "get_pool",
                        lambda platform, tag, lo, hi: [{"id": "1A", "title": "t", "rating": lo}])
    recs = recommender.get_recommendations(_candidates("dp"), "codeforces", (1100, 1300, 1301, 1700), avg=1200)
    assert recs[0]["problems"][0] == {"id": "1A", "title": "t", "rating": 1100, "tier": 0, "tier_name": "CF 1100"}


# ── 범위 ──

def test_auto_band_challenges_up_to_five_tiers_above():
    assert recommender.bands("boj", 10.0) == (9, 12, 13, 15)
    assert recommender.range_description("boj", recommender.bands("boj", 10.0)) == "Silver II ~ Gold I"


def test_a_chosen_range_is_split_into_easier_and_harder_halves():
    assert recommender.bands("boj", 10.0, 11, 20) == (11, 15, 16, 20)
    assert recommender.bands("boj", 10.0, 16, 16) == (16, 16, 16, 16)
    assert recommender.bands("codeforces", 1200, 1200, 1600) == (1200, 1400, 1401, 1600)
    assert recommender.bands("leetcode", 2.0, 1, 3) == (1, 2, 3, 3)


def test_one_chosen_end_keeps_the_other_end_automatic_but_at_least_as_wide():
    """자동 범위는 평균 10 에서 9~15(폭 6). 다른 끝은 자동 끝이되, 범위가 폭 6 보다 좁아지면 넓힌다.
    넓히지 않으면 자동 끝 바로 근처를 고를 때 범위가 한 티어로 줄어든다(최소 15 → 15~15)."""
    assert recommender.bands("boj", 10.0, 7, None) == (7, 11, 12, 15)       # 최대는 자동(15)
    assert recommender.bands("boj", 10.0, 11, None) == (11, 14, 15, 17)     # 자동(15)이면 폭 4 → 6 으로
    assert recommender.bands("boj", 10.0, 15, None) == (15, 18, 19, 21)
    assert recommender.bands("boj", 10.0, 21, None) == (21, 24, 25, 27)     # 다이아 V ~ 루비 IV
    assert recommender.bands("boj", 10.0, 28, None) == (28, 29, 30, 30)     # 루비 I 에서 멈춘다
    assert recommender.bands("boj", 10.0, None, 9) == (3, 6, 7, 9)          # 아래로도 같다
    assert recommender.bands("boj", 10.0, None, 5) == (1, 3, 4, 5)          # 브론즈 V 에서 멈춘다
    assert recommender.bands("boj", 20.0, 1, None) == (1, 13, 14, 25)       # 넓으면 자동 끝 그대로
    assert recommender.bands("codeforces", 1200, 2400, None) == (2400, 2700, 2701, 3000)


# ── 이유 ──

def test_reason_tells_what_was_counted():
    candidate = {"solve_count": 2, "last_solved_at": "2026-10-28T00:00:00+00:00", "days_since": 45, "poor_ratio": 0.5}
    assert recommender.reason_text("boj", candidate, 10.0) == "Silver IV 이상에서 2문제 · 마지막 기록 45일 전 · 비효율 판정 50%"
    unseen = {"solve_count": 0, "last_solved_at": "", "days_since": 365, "poor_ratio": 0.0}
    assert recommender.reason_text("boj", unseen, 10.0) == "Silver IV 이상에서 푼 문제 없음"
    assert recommender.reason_text("codeforces", unseen, 1200) == "푼 문제 없음"


# ── 엔드포인트 ──

@pytest.fixture
def recommend_client(minimal_app):
    return minimal_app(recommend.router)


@pytest.mark.parametrize("query, detail", [
    ("platform=boj&min=0", "난이도는 1~30 사이여야 합니다."),
    ("platform=boj&max=31", "난이도는 1~30 사이여야 합니다."),
    ("platform=codeforces&min=700", "난이도는 800~3500 사이여야 합니다."),
    ("platform=boj&min=20&max=11", "최소 난이도가 최대 난이도보다 큽니다."),
])
def test_out_of_range_requests_are_400(recommend_client, query, detail):
    resp = recommend_client.get(f"/api/recommend?{query}")
    assert resp.status_code == 400 and resp.json()["detail"] == detail


def test_chosen_range_reaches_the_search_and_the_response(recommend_client, monkeypatch):
    _boj_solved(1, 10, ["다이나믹 프로그래밍"])
    calls = []

    def _get_pool(platform, tag, lo, hi):
        calls.append((tag, lo, hi))
        return [p for p in (_boj(f"{tag}-17", 17), _boj(f"{tag}-19", 19)) if lo <= p["tier"] <= hi]

    monkeypatch.setattr(problem_pool, "get_pool", _get_pool)
    body = recommend_client.get("/api/recommend?platform=boj&min=16&max=20").json()
    assert body["range"] == {"min": 16, "max": 20}
    assert body["tier_range"] == "Platinum V ~ Platinum I"
    assert {(lo, hi) for _, lo, hi in calls} == {(16, 18), (19, 20)}
    assert len(body["recommendations"]) == recommender.WANT_TAGS
    first = body["recommendations"][0]
    assert [p["id"] for p in first["problems"]] == [f"{first['tag_key']}-17", f"{first['tag_key']}-19"]
    assert first["reason"] == "Silver IV 이상에서 푼 문제 없음"
    assert body["weak_tags"] == [rec["tag"] for rec in body["recommendations"]]


def test_demo_has_the_real_response_shape_and_its_auto_range(recommend_client, monkeypatch):
    real = recommend_client.get("/api/recommend?platform=boj").json()
    monkeypatch.setattr(recommend, "IS_DEMO", True)
    for platform in ("boj", "codeforces", "leetcode"):
        body = recommend_client.get(f"/api/recommend?platform={platform}").json()
        assert body.keys() == real.keys(), platform
        assert body["recommendations"] and all(rec["reason"] for rec in body["recommendations"])
        band = recommender.bands(platform, recommend.DEMO_RECOMMEND_AVG[platform])
        assert body["range"] == {"min": band[0], "max": band[3]}
        assert body["tier_range"] == recommender.range_description(platform, band)


def test_demo_keeps_only_problems_in_the_chosen_range(recommend_client, monkeypatch):
    monkeypatch.setattr(recommend, "IS_DEMO", True)
    body = recommend_client.get("/api/recommend?platform=codeforces&min=1400&max=1500").json()
    ratings = [p["rating"] for rec in body["recommendations"] for p in rec["problems"]]
    assert ratings and all(1400 <= r <= 1500 for r in ratings)
    assert body["range"] == {"min": 1400, "max": 1500}
    empty = recommend_client.get("/api/recommend?platform=boj&min=26").json()
    assert (empty["recommendations"], empty["empty_reason"]) == ([], "no_match")
    assert recommend_client.get("/api/recommend?platform=boj&min=31").status_code == 400
