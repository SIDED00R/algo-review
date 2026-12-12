"""추천 후보 = 핵심 태그, 수준 근처 집계, 문제 없는 태그 건너뛰기, 범위 지정, 추천 이유.

운영에서 백준 추천이 비던 원인(2026-12): 거의 안 푼 희귀 태그(런타임 전의 전처리 등)가 취약 1~3위가 되고,
그 태그엔 1000명 이상 푼 문제가 없어 세 태그 모두 0건이었다.
"""
import pytest

import db
import problem_pool
import recommender
from routes import recommend


@pytest.fixture
def boj_keys(monkeypatch):
    """저장된 이름 → solved.ac key. 테스트에서는 이름을 그대로 key 로 쓴다."""
    monkeypatch.setattr(recommender, "get_tag_key_by_name", lambda name: name)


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

def test_a_rare_tag_is_never_a_candidate_but_unsolved_core_tags_are(boj_keys):
    _boj_solved(1, 10, ["precompute", "dp"])
    candidates = recommender.weak_core_tags("boj", 10.0)
    keys = [c["search_tag"] for c in candidates]
    assert "precompute" not in keys
    assert set(keys) == {key for key, _ in recommender.CORE_TAGS["boj"]}, "안 푼 핵심 태그도 후보여야 한다"
    assert next(c for c in candidates if c["search_tag"] == "dp")["tag"] == "다이나믹 프로그래밍"


def test_many_easy_solves_do_not_make_a_tag_look_strong_at_my_level(boj_keys):
    """평균 실버 I(10)이면 실버 IV(7) 이상만 센다 — 브론즈 구현 문제 50개는 지금 수준의 구현 실력이 아니다."""
    for pid in range(1, 51):
        _boj_solved(pid, 2, ["impl"])
    for pid in range(100, 105):
        _boj_solved(pid, 10, ["dp"])
    by_key = {c["search_tag"]: c for c in recommender.weak_core_tags("boj", 10.0)}
    assert by_key["impl"]["solve_count"] == 0
    assert by_key["dp"]["solve_count"] == 5
    assert by_key["impl"]["weakness_score"] > by_key["dp"]["weakness_score"]


def test_no_history_means_no_candidates(boj_keys):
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


def test_one_chosen_end_keeps_the_other_end_automatic_but_valid():
    """자동 범위는 평균 10 에서 9~15(폭 6). 준 끝이 그 밖이면 폭 6 만큼 떨어진 곳이 다른 끝이다."""
    assert recommender.bands("boj", 10.0, 11, None) == (11, 13, 14, 15)     # 최대는 자동(15)
    assert recommender.bands("boj", 10.0, 21, None) == (21, 24, 25, 27)     # 다이아 V 부터 6 위까지
    assert recommender.bands("boj", 10.0, 28, None) == (28, 29, 30, 30)     # 루비 I 에서 멈춘다
    assert recommender.bands("boj", 10.0, None, 5) == (1, 3, 4, 5)          # 아래로도 같다(브론즈 V 에서 멈춤)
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


def test_chosen_range_reaches_the_search_and_the_response(recommend_client, monkeypatch, boj_keys):
    _boj_solved(1, 10, ["dp"])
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
