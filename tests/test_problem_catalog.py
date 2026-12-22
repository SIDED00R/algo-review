"""문제 목록 — 새 문제만 더하는 수집, 찾기 조건, 검색어 해석."""

import pytest

import db
import problem_catalog
from problem_query import ProblemQuery, parse_problem_query


def _build_problem(problem_id, title="제목", level=5, tag_keys=("math",), solved_count=0):
    return {
        "problem_reference": str(problem_id),
        "problem_id": problem_id,
        "title": title,
        "level": level,
        "tags": list(tag_keys),
        "tag_keys": list(tag_keys),
        "solved_count": solved_count,
    }


def _get_references(result):
    return [problem["problem_reference"] for problem in result["problems"]]


@pytest.fixture
def boj_site(monkeypatch):
    """백준 목록 대역. 돌려준 목록에 문제를 더하면 사이트에 새 문제가 올라온 것이 된다. 다른 두 사이트는 비어 있다."""
    site = [_build_problem(1000), _build_problem(1001), _build_problem(1002)]
    client = problem_catalog.api_client
    monkeypatch.setattr(problem_catalog.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(
        client, "list_boj_problems_after", lambda number: [row for row in site if row["problem_id"] > number][:2]
    )
    monkeypatch.setattr(client, "list_recent_boj_problems", lambda page: site[-2:] if page == 1 else [])
    monkeypatch.setattr(client, "list_codeforces_problems", list)
    monkeypatch.setattr(client, "list_leetcode_problems", list)
    return site


def test_update_catalog_boj_second_run_adds_only_new_problem_and_refreshes_recent_level(boj_site):
    """새 백준 문제는 난이도가 며칠 뒤에 붙는다. 다음 확인이 최근 문제를 다시 읽어 채운다."""
    assert problem_catalog.update_catalog("boj") == (3, True)
    boj_site[2] = _build_problem(1002, level=12)
    boj_site.append(_build_problem(1003, level=0))

    assert problem_catalog.update_catalog("boj") == (1, True)

    found = db.search_problems(words=[], platform="boj")
    assert found["total"] == 4
    assert {problem["problem_reference"]: problem["tier"] for problem in found["problems"]} == {
        "1000": 5,
        "1001": 5,
        "1002": 12,
        "1003": 0,
    }


def test_update_due_catalogs_within_a_week_does_not_read_sites_again(boj_site, monkeypatch):
    assert problem_catalog.update_due_catalogs() == {"boj": 3, "codeforces": 0, "leetcode": 0}
    boj_site.append(_build_problem(1003))

    assert problem_catalog.update_due_catalogs() == {}

    monkeypatch.setattr(problem_catalog, "UPDATE_INTERVAL", -problem_catalog.UPDATE_INTERVAL)
    for platform in ("boj", "codeforces", "leetcode"):
        db.schedule_problem_catalog(platform, "2000-01-01T00:00:00+00:00")
    assert problem_catalog.update_due_catalogs()["boj"] == 1


def test_search_problems_same_number_first_then_popular_and_filters_by_tag_and_solved():
    db.save_problems(
        "boj",
        [
            _build_problem(1916, "최소비용 구하기", 11, ("shortest_path",), 100),
            _build_problem(1753, "최단경로", 12, ("shortest_path",), 300),
            _build_problem(19160, "다른 문제", 12, ("math",), 900),
        ],
    )
    db.save_solved_problem(problem_id=1753, title="최단경로", tier=12, tags=[], platform="boj")

    assert _get_references(db.search_problems(words=["1916"])) == ["1916", "19160"]
    assert _get_references(db.search_problems(words=[], tag_keys={"boj": "shortest_path"})) == ["1753", "1916"]
    assert _get_references(db.search_problems(words=[], low=12, high=12, status="unsolved")) == ["19160"]
    assert db.search_problems(words=[])["solved_total"] == 1
    assert db.pick_random_problem(words=["최소비용"])["problem_reference"] == "1916"


@pytest.mark.parametrize(
    "text, platform, expected",
    [
        ("골드 dp", "", ProblemQuery("boj", 11, 15, ["dp"])),
        ("골드 3", "", ProblemQuery("boj", 13, 13, [])),
        ("g3 최단", "", ProblemQuery("boj", 13, 13, ["최단"])),
        ("codeforces 1400 graphs", "", ProblemQuery("codeforces", 1400, 1400, ["graphs"])),
        ("leetcode easy", "", ProblemQuery("leetcode", 1, 1, [])),
        ("1400", "", ProblemQuery("", None, None, ["1400"])),
        ("gold mine", "", ProblemQuery("", None, None, ["gold", "mine"])),
        ("골드", "codeforces", ProblemQuery("codeforces", None, None, ["골드"])),
    ],
)
def test_parse_problem_query_splits_level_from_words(text, platform, expected):
    assert parse_problem_query(text, platform) == expected
