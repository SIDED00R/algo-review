"""문제 목록 — 새 문제를 더하고 늦게 붙는 난이도를 채우는 수집, 찾기 조건, 검색어 해석."""

from datetime import datetime
from types import SimpleNamespace

import pytest
import requests

import db
from services import problem_catalog
from services.problem_query import ProblemQuery, parse_problem_query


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
        client, "list_boj_problems_after", lambda number: [row for row in site if row["problem_id"] > number][:50]
    )
    monkeypatch.setattr(client, "list_codeforces_problems", list)
    monkeypatch.setattr(client, "list_leetcode_problems", list)
    return site


@pytest.fixture
def set_now(monkeypatch):
    """problem_catalog 이 읽는 현재 시각을 정한다."""

    def _apply(iso):
        monkeypatch.setattr(problem_catalog, "datetime", SimpleNamespace(now=lambda tz: datetime.fromisoformat(iso)))

    return _apply


def test_update_due_catalogs_boj_many_new_problems_still_refreshes_earlier_level(boj_site, set_now):
    """새 백준 문제는 난이도가 며칠 뒤에 붙는다. 그 사이 새 문제가 많이 올라와도 다음 확인이 채운다."""
    set_now("2026-01-01T00:00:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 3, "codeforces": 0, "leetcode": 0}
    boj_site[2] = _build_problem(1002, level=12)
    boj_site.extend(_build_problem(number, level=0) for number in range(1003, 1303))

    set_now("2026-01-08T00:00:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 300, "codeforces": 0, "leetcode": 0}

    assert db.get_problem("boj", "1002")["tier"] == 12
    assert db.get_problem("boj", "1302")["tier"] == 0


def test_update_due_catalogs_within_a_week_does_not_read_sites_again(boj_site, set_now):
    set_now("2026-01-01T00:00:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 3, "codeforces": 0, "leetcode": 0}
    boj_site.append(_build_problem(1003))

    set_now("2026-01-07T23:59:00+00:00")
    assert problem_catalog.update_due_catalogs() == {}

    set_now("2026-01-08T00:00:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 1, "codeforces": 0, "leetcode": 0}


def _refuse_request(number):
    raise requests.HTTPError(response=SimpleNamespace(status_code=403))


def test_update_due_catalogs_boj_failed_reads_only_boj_again_after_ten_minutes(boj_site, set_now, monkeypatch):
    set_now("2026-01-01T00:00:00+00:00")
    with monkeypatch.context() as outage:
        outage.setattr(problem_catalog.api_client, "list_boj_problems_after", _refuse_request)
        assert problem_catalog.update_due_catalogs() == {"codeforces": 0, "leetcode": 0}

    set_now("2026-01-01T00:10:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 3}


def test_update_due_catalogs_boj_page_limit_reached_continues_after_ten_minutes(boj_site, set_now):
    """한 번에 40쪽(2,000문제)까지 읽는다."""
    boj_site.extend(_build_problem(number) for number in range(1003, 3100))
    set_now("2026-01-01T00:00:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 2000, "codeforces": 0, "leetcode": 0}

    set_now("2026-01-01T00:10:00+00:00")
    assert problem_catalog.update_due_catalogs() == {"boj": 100}


@pytest.fixture
def three_problems():
    db.save_problems(
        "boj",
        [
            _build_problem(19160, "다른 문제", 12, ("math",), 900),
            _build_problem(1916, "최소비용 구하기", 11, ("shortest_path",), 100),
            _build_problem(1753, "최단경로", 12, ("shortest_path",), 300),
        ],
    )


def test_search_problems_number_lists_exact_match_before_more_popular(three_problems):
    assert _get_references(db.search_problems(words=["1916"])) == ["1916", "19160"]


def test_search_problems_tag_lists_tagged_problems_by_popularity(three_problems):
    assert _get_references(db.search_problems(words=[], tag_keys={"boj": "shortest_path"})) == ["1753", "1916"]


def test_search_problems_unsolved_in_level_range_excludes_solved_problem(three_problems):
    db.save_solved_problem(problem_id=1753, title="최단경로", tier=12, tags=[], platform="boj")
    assert _get_references(db.search_problems(words=[], low=12, high=12, status="unsolved")) == ["19160"]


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
def test_parse_problem_query_level_mixed_with_words_splits_level_from_words(text, platform, expected):
    assert parse_problem_query(text, platform) == expected
