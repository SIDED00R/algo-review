"""/api/review/pending 이 저장소에 이미 있는 문제의 README 를 문제 설명 없이 덮어쓰지 않는지.

이미 올린 문제도 LLM 리뷰가 실패하면 이 경로로 다시 올라온다. 본문 수집이 실패했을 때
문제 설명 없는 README 로 덮어쓰면 저장소의 문제 설명이 지워진다.
"""

import pytest

import db
from routes import pending_review, problem_resolve, repository_upload

_REQUEST = {"platform": "boj", "problem_id": 1000, "code": "print(1)", "language": "Python 3"}
_STATEMENT = "【문제】\n두 정수 A와 B를 입력받는다.\n\n【입력】\n첫 줄에 A와 B.\n\n【출력】\nA+B."


@pytest.fixture
def github_doubles(monkeypatch):
    """GitHub·solved.ac·백준 경계를 대역으로 바꾼다. 저장소에는 이 문제의 README 가 이미 있고
    백준 본문 수집은 실패한다. push 한 파일 목록들을 담는 목록을 돌려준다."""
    pushed = []
    monkeypatch.setattr(
        problem_resolve.api_client,
        "get_boj_problem_information",
        lambda problem_id: {"id": problem_id, "title": "A+B", "tier": 1, "tier_name": "Bronze V", "tags": ["math"]},
    )
    monkeypatch.setattr(repository_upload.api_client, "get_boj_problem_sections", lambda problem_id: None)
    monkeypatch.setattr(repository_upload.api_client, "get_github_file_sha", lambda repository, path, token: "sha123")
    monkeypatch.setattr(
        repository_upload.api_client,
        "push_files_to_github",
        lambda repository, token, files, message: pushed.append(files) or True,
    )
    db.save_github_settings(access_token="token", github_username="me", target_repository="me/solutions")
    return pushed


def test_api_review_pending_scrape_failure_with_existing_readme_returns_502_without_push(
    minimal_application, github_doubles
):
    response = minimal_application(pending_review.router).post("/api/review/pending", json=_REQUEST)

    assert response.status_code == 502
    assert github_doubles == []
    assert db.get_reviews_by_problem("boj", "1000") == []


def test_api_review_pending_scrape_failure_without_readme_pushes_without_statement(
    minimal_application, github_doubles, monkeypatch
):
    """지킬 README 가 없는 최초 등록까지 502 로 막으면 본문을 못 받는 동안 그 문제는 올릴 수 없다(#101 회귀)."""
    monkeypatch.setattr(repository_upload.api_client, "get_github_file_sha", lambda repository, path, token: None)

    response = minimal_application(pending_review.router).post("/api/review/pending", json=_REQUEST)

    assert response.status_code == 200
    assert "## 문제 설명" not in github_doubles[0][0]["content"]


def _save_reviewed_round_with_statement():
    db.save_review(
        problem_id=1000,
        title="A+B",
        tier=1,
        tier_name="Bronze V",
        tags=["math"],
        code="print(0)",
        feedback="",
        efficiency="good",
        strengths=[],
        weaknesses=[],
        platform="boj",
        problem_reference="1000",
        language="Python 3",
        problem_statement=_STATEMENT,
    )


def test_api_review_pending_scrape_failure_with_pasted_statement_keeps_statement_in_readme(
    minimal_application, github_doubles
):
    response = minimal_application(pending_review.router).post(
        "/api/review/pending", json={**_REQUEST, "problem_statement": _STATEMENT}
    )

    assert response.status_code == 200
    readme = github_doubles[0][0]["content"]
    assert "## 문제 설명\n\n두 정수 A와 B를 입력받는다.\n" in readme
    assert "## 입력\n\n첫 줄에 A와 B.\n" in readme
    assert "## 출력\n\nA+B.\n" in readme


def test_api_review_pending_scrape_failure_with_stored_statement_keeps_statement_in_readme(
    minimal_application, github_doubles
):
    _save_reviewed_round_with_statement()

    response = minimal_application(pending_review.router).post("/api/review/pending", json=_REQUEST)

    assert response.status_code == 200
    readme = github_doubles[0][0]["content"]
    assert "## 문제 설명\n\n두 정수 A와 B를 입력받는다.\n" in readme
    assert "## 입력\n\n첫 줄에 A와 B.\n" in readme
    assert "## 출력\n\nA+B.\n" in readme


def test_api_review_pending_blank_statement_with_stored_statement_keeps_stored_statement(
    minimal_application, github_doubles
):
    """공백뿐인 본문을 본문으로 보면 README 의 문제 설명이 공백으로 덮이고, 저장된 그 공백이 이후 회차의 폴백을 가린다."""
    _save_reviewed_round_with_statement()

    response = minimal_application(pending_review.router).post(
        "/api/review/pending", json={**_REQUEST, "problem_statement": " \n "}
    )

    assert response.status_code == 200
    assert "## 문제 설명\n\n두 정수 A와 B를 입력받는다.\n" in github_doubles[0][0]["content"]
    assert db.get_stored_problem_statement("boj", "1000") == _STATEMENT
