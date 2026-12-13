"""문제 본문 백필: README 파싱, 저장소 트리 조회, 빈 본문만 채우는 저장.

README 파서는 두 형식을 되읽는다. 이 앱의 `build_readme` 가 쓴 것과 BaekjoonHub 가 쓴 것
(### 헤더, 헤더 뒤 공백, HTML 본문)이다.
"""

import sys
from unittest.mock import MagicMock
from urllib.parse import unquote

import pytest
import requests

import backfill_statements as backfill
import clients.github as github_client
import db
from routes import problem_resolve
from routes.repository_upload import build_readme

# BaekjoonHub 는 폴더명의 공백을 U+2005(four-per-em space)로 바꾼다.
FOUR_PER_EM = " "


def _build_baekjoonhub_readme(title, number, description):
    """BaekjoonHub 가 쓰는 형태 — ### 헤더, 헤더 뒤 공백, 본문이 HTML."""
    return (
        f"# [Silver II] {title} - {number} \n\n"
        f"[문제 링크](https://www.acmicpc.net/problem/{number}) \n\n"
        "### 성능 요약\n\n메모리: 32412 KB, 시간: 6028 ms\n\n"
        "### 분류\n\n브루트포스 알고리즘\n\n"
        "### 제출 일자\n\n2026년 4월 11일 09:08:45\n\n"
        f"### 문제 설명\n\n<p>{description}</p>\n\n"
        "### 입력 \n\n <p>첫째 줄에 N과 S가 주어진다. (1 ≤ N ≤ 20)</p>\n\n"
        "### 출력 \n\n <p>첫째 줄에 경우의 수를 출력한다.</p>\n"
    )


def test_parse_readme_sections_build_readme_output_returns_statement_sections_only():
    """리뷰 섹션과 머리말은 문제 본문이 아니다. 섞이면 LLM 프롬프트가 오염된다."""
    readme = build_readme(
        problem_reference="1000",
        title="A+B",
        tier_name="Bronze V",
        tags=["수학", "구현"],
        language="Python 3",
        url="https://boj.kr/1000",
        description="두 정수 A와 B를 입력받은 다음, A+B를 출력하는 프로그램을 작성하시오.",
        input_description="첫째 줄에 A와 B가 주어진다. (0 < A, B < 10)",
        output_description="첫째 줄에 A+B를 출력한다.",
        review={
            "efficiency": "good",
            "complexity": "O(1)",
            "feedback": "좋다",
            "strengths": ["간결"],
            "weaknesses": [],
        },
    )
    assert backfill.parse_readme_sections(readme) == (
        "【문제】\n두 정수 A와 B를 입력받은 다음, A+B를 출력하는 프로그램을 작성하시오.\n\n"
        "【입력】\n첫째 줄에 A와 B가 주어진다. (0 < A, B < 10)\n\n"
        "【출력】\n첫째 줄에 A+B를 출력한다."
    )


def test_parse_readme_sections_baekjoonhub_html_readme_returns_plain_statement():
    readme = _build_baekjoonhub_readme(
        "부분수열의 합", 1182, "N개의 정수로 이루어진 수열에서 합이 S가 되는 경우의 수를 구하시오."
    )

    assert backfill.parse_readme_sections(readme) == (
        "【문제】\nN개의 정수로 이루어진 수열에서 합이 S가 되는 경우의 수를 구하시오.\n\n"
        "【입력】\n첫째 줄에 N과 S가 주어진다. (1 ≤ N ≤ 20)\n\n"
        "【출력】\n첫째 줄에 경우의 수를 출력한다."
    )


def test_parse_readme_sections_readme_without_statement_returns_empty():
    """본문 없이 올라간 README 는 빈 문자열이어야 백필이 건너뛴다."""
    readme = build_readme(
        problem_reference="1000",
        title="A+B",
        tier_name="Bronze V",
        tags=[],
        language="Python 3",
        url="https://boj.kr/1000",
    )

    assert backfill.parse_readme_sections(readme) == ""


def _fake_github_get(tree, readme_by_path):
    """GitHub 트리 API 와 raw 파일 요청에 답하는 requests.get 대역."""

    def get(url, headers=None, timeout=None):
        response = MagicMock()
        response.raise_for_status.return_value = None
        response.json.return_value = {"tree": tree}
        response.text = next((text for path, text in readme_by_path.items() if unquote(url).endswith(path)), "")
        return response

    return get


def test_fetch_boj_statement_first_candidate_without_body_uses_next(monkeypatch):
    """같은 문제에 폴더가 둘 있을 수 있다(앱이 올린 것 + BaekjoonHub 것). 본문이 나오는 것을 쓴다."""
    empty = "백준/Unrated/1182번. 부분수열의 합/README.md"
    good = "백준/Silver/1182." + FOUR_PER_EM + "부분수열의" + FOUR_PER_EM + "합/README.md"
    readme_by_path = {
        empty: build_readme(
            problem_reference="1182", title="부분수열의 합", tier_name="Unrated", tags=[], language="Python 3", url=""
        ),
        good: _build_baekjoonhub_readme("부분수열의 합", 1182, "합이 S가 되는 경우의 수를 구하시오."),
    }
    monkeypatch.setattr(github_client.requests, "get", _fake_github_get([], readme_by_path))

    statement, source = backfill.fetch_boj_statement(
        {"problem_reference": "1182"}, "me/solutions", "tok", {1182: [empty, good]}
    )

    assert (statement, source) == (
        "【문제】\n합이 S가 되는 경우의 수를 구하시오.\n\n"
        "【입력】\n첫째 줄에 N과 S가 주어진다. (1 ≤ N ≤ 20)\n\n"
        "【출력】\n첫째 줄에 경우의 수를 출력한다.",
        good,
    )


def _seed(problem_reference, platform="boj", title="A+B", tier_name="Bronze V", statement=""):
    db.save_review(
        problem_id=int(problem_reference) if problem_reference.isdigit() else 0,
        title=title,
        tier=1,
        tags=["수학"],
        code="print(1)",
        feedback="f",
        efficiency="good",
        platform=platform,
        problem_reference=problem_reference,
        tier_name=tier_name,
        language="Python 3",
        problem_statement=statement,
    )


def test_set_problem_statement_existing_statement_keeps_value():
    """사용자가 붙여 넣은 원문이 백필 값으로 덮이면 안 된다."""
    _seed("1000", statement="사용자가 직접 붙여 넣은 원문")

    db.set_problem_statement("boj", "1000", "백필로 넣으려는 값")

    assert db.get_reviews_by_problem("boj", "1000")[0]["problem_statement"] == "사용자가 직접 붙여 넣은 원문"


def test_set_problem_statement_empty_rows_of_problem_all_filled(at_time):
    at_time("2024-01-01T00:00:00")
    _seed("1000")
    at_time("2024-01-02T00:00:00")
    _seed("1000")

    db.set_problem_statement("boj", "1000", "【문제】\n본문")

    rows = db.get_reviews_by_problem("boj", "1000")
    assert (rows[0]["problem_statement"], rows[1]["problem_statement"]) == ("【문제】\n본문", "【문제】\n본문")


def _raise_connection_error(*args, **kwargs):
    raise requests.ConnectionError("blocked")


def test_resolve_statement_boj_scrape_failure_returns_empty(monkeypatch):
    """수집 실패 문자열이 LLM 프롬프트의 문제 설명 자리로 흘러가면 안 된다."""
    monkeypatch.setattr(requests, "get", _raise_connection_error)

    assert problem_resolve.resolve_statement("boj", {"problem_reference": "1000"}) == ""


def test_get_boj_readme_paths_repository_tree_returns_readmes_by_problem_number(monkeypatch):
    """폴더명을 조립하지 않고 번호로 트리를 뒤진다.

    BaekjoonHub 는 공백을 U+2005 로, 특수문자를 전각으로 바꾸고 `번` 을 붙이지 않으며, 티어 폴더도 저장 당시 값이라
    DB 와 다를 수 있다.
    """
    baekjoonhub_readme = "백준/Silver/1182." + FOUR_PER_EM + "부분수열의 합/README.md"
    application_readme = "백준/Gold/1182번. 부분수열의 합/README.md"
    english_root_readme = "boj/Bronze/1000. A＋B/README.md"
    tree = [
        {"type": "blob", "path": baekjoonhub_readme},
        {"type": "blob", "path": "백준/Silver/1182." + FOUR_PER_EM + "부분수열의 합/solution.py"},
        {"type": "blob", "path": application_readme},
        {"type": "blob", "path": english_root_readme},
        # 번호 뒤에 `.` 이 없으면 문제 폴더가 아니다.
        {"type": "blob", "path": "백준/Gold/2024 대회 후기/README.md"},
        # 깊이가 4 가 아니거나 README 가 문제 폴더 바로 아래가 아닌 항목
        {"type": "blob", "path": "백준/Gold/9999. 제목/README.md/x"},
        {"type": "blob", "path": "백준/Gold/9998. 제목/sub/README.md"},
        {"type": "blob", "path": "백준/README.md"},
        # BOJ 루트가 아닌 폴더
        {"type": "blob", "path": "Codeforces/Div2/777. Watermelon/README.md"},
        {"type": "tree", "path": "백준/Gold/8888. 제목/README.md"},
    ]
    monkeypatch.setattr(github_client.requests, "get", _fake_github_get(tree, {}))

    assert github_client.get_boj_readme_paths("me/solutions", "tok") == {
        1182: [baekjoonhub_readme, application_readme],
        1000: [english_root_readme],
    }


def test_fetch_repository_tree_truncated_tree_raises(monkeypatch):
    """GitHub 가 잘라 준 트리를 성공으로 취급하면 가져오기와 백필이 조용히 일부 문제를 누락한다."""
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {
        "tree": [{"type": "blob", "path": "백준/Gold/1000. A+B/README.md"}],
        "truncated": True,
    }
    monkeypatch.setattr(github_client.requests, "get", lambda *args, **kwargs: response)

    with pytest.raises(ValueError):
        github_client.fetch_repository_tree("me/solutions", "tok")


_README_PATH = "백준/Silver/1000. A+B/README.md"


def _run_backfill(monkeypatch, statement_body, *flags):
    """BOJ 리뷰 한 건과 GitHub 연결을 DB 에 두고, 그 README 의 문제 설명이 `statement_body` 인 저장소로 main() 을 돌린다."""
    _seed("1000")
    db.save_github_settings("tok", "me", "me/solutions")
    readme = f"# A+B\n\n## 문제 설명\n\n{statement_body}\n"
    tree = [{"type": "blob", "path": _README_PATH}]
    monkeypatch.setattr(github_client.requests, "get", _fake_github_get(tree, {_README_PATH: readme}))
    monkeypatch.setattr(sys, "argv", ["backfill_statements.py", *flags])
    backfill.main()
    return db.get_reviews_by_problem("boj", "1000")[0]["problem_statement"]


def test_backfill_main_statement_one_short_of_minimum_is_not_stored(monkeypatch):
    # 조립된 본문 `【문제】\n...` 이 39자다(MIN_STATEMENT_LENGTH 40).
    assert _run_backfill(monkeypatch, "두 정수 A와 B를 받아 A+B를 출력하는 프로그램을 짜시오.", "--apply") == ""


def test_backfill_main_statement_at_minimum_is_stored(monkeypatch):
    # 조립된 본문 `【문제】\n...` 이 40자다(MIN_STATEMENT_LENGTH 40).
    assert _run_backfill(monkeypatch, "두 정수 A와 B를 받아 A+B를 출력하는 프로그램을 작성하라.", "--apply") == (
        "【문제】\n두 정수 A와 B를 받아 A+B를 출력하는 프로그램을 작성하라."
    )


def test_backfill_main_without_apply_writes_nothing(monkeypatch):
    assert _run_backfill(monkeypatch, "두 정수 A와 B를 받아 A+B를 출력하는 프로그램을 작성하라.") == ""


def test_backfill_main_codeforces_scrape_failure_is_not_stored(monkeypatch):
    """수집 실패 문자열을 저장하면 그 문제의 리뷰가 resolve_statement 를 통해 영구히 오염된다."""
    _seed("4A", platform="codeforces", title="Watermelon", tier_name="Codeforces 800")
    monkeypatch.setattr(requests, "get", _raise_connection_error)
    monkeypatch.setattr(backfill.time, "sleep", lambda seconds: None)
    monkeypatch.setattr(sys, "argv", ["backfill_statements.py", "--apply"])

    backfill.main()

    assert db.get_reviews_by_problem("codeforces", "4A")[0]["problem_statement"] == ""
