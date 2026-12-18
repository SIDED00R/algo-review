"""push_review_bundle 이 저장소의 기존 README 를 본문 없이 덮어쓰지 않는지.

본문 수집이 실패했고 README 가 이미 있으면 502 로 막고 GitHub push 를 아예 시도하지 않는다.
두 플랫폼과 두 실패 표현(None, 빈 섹션)을 함께 돌린다 — 한쪽만 덮으면 다른 쪽 수집 함수가
실패를 다르게 표현할 때 가드가 무효인 채로 통과한다.
"""

import pytest
import requests
from fastapi import HTTPException

import db
from routes import github_push, repository_upload

_CODEFORCES_ARGUMENTS = dict(
    platform="codeforces",
    problem_reference="4A",
    title="Watermelon",
    tier_name="Codeforces 800",
    tags=["math"],
    language="Python 3",
    code="print(1)",
)
_BOJ_ARGUMENTS = dict(
    platform="boj",
    problem_reference="1000",
    title="A+B",
    tier_name="Bronze V",
    tags=["arithmetic"],
    language="Python 3",
    code="print(1)",
)

_EMPTY_SECTIONS = {"description": "", "input": "", "output": ""}


def _install_github_doubles(monkeypatch, sha_lookup) -> list:
    """README 존재 확인과 push 를 대역으로 바꾼다. push 한 파일 목록들을 담는 목록을 돌려준다.

    `get_github_file_sha` 를 빼먹으면 실제 api.github.com 으로 나가고, 그 401 예외가
    "있다" 로 삼켜져 틀린 이유로 초록이 된다.
    """
    pushed = []
    monkeypatch.setattr(repository_upload.api_client, "get_github_file_sha", sha_lookup)
    monkeypatch.setattr(
        repository_upload.api_client,
        "push_files_to_github",
        lambda repository, token, files, message: pushed.append(files) or True,
    )
    return pushed


def _return_readme_sha(repository, path, token):
    return "sha123"


@pytest.mark.parametrize(
    "arguments,fetcher,failure_value",
    [
        (_BOJ_ARGUMENTS, "get_boj_problem_sections", None),
        (_CODEFORCES_ARGUMENTS, "get_codeforces_problem_sections", _EMPTY_SECTIONS),
    ],
    ids=["boj-none", "codeforces-empty"],
)
def test_push_review_bundle_scrape_failure_with_existing_readme_raises_502_without_push(
    monkeypatch, arguments, fetcher, failure_value
):
    monkeypatch.setattr(repository_upload.api_client, fetcher, lambda *args, **kwargs: failure_value)
    pushed = _install_github_doubles(monkeypatch, _return_readme_sha)

    with pytest.raises(HTTPException) as caught:
        repository_upload.push_review_bundle("owner/repo", "token", **arguments)

    assert caught.value.status_code == 502
    assert pushed == []


def test_push_review_bundle_readme_check_failure_raises_502_without_push(monkeypatch):
    """확인 자체가 실패하면 '있다'로 본다 — 불확실할 때 덮어쓰면 지켜야 할 문서를 지운다."""

    def _fail_sha_lookup(repository, path, token):
        raise requests.ConnectionError("network")

    monkeypatch.setattr(repository_upload.api_client, "get_boj_problem_sections", lambda *args, **kwargs: None)
    pushed = _install_github_doubles(monkeypatch, _fail_sha_lookup)

    with pytest.raises(HTTPException) as caught:
        repository_upload.push_review_bundle("owner/repo", "token", **_BOJ_ARGUMENTS)

    assert caught.value.status_code == 502
    assert pushed == []


def test_api_push_review_blank_description_with_existing_readme_returns_502_without_push(
    minimal_application, monkeypatch
):
    """공백뿐인 description 을 본문으로 보면 스크래핑과 README 확인을 건너뛰고 문제 설명을 공백으로 덮어쓴다."""
    monkeypatch.setattr(repository_upload.api_client, "get_boj_problem_sections", lambda problem_id: None)
    pushed = _install_github_doubles(monkeypatch, _return_readme_sha)
    db.save_github_settings(access_token="token", github_username="me", target_repository="owner/repo")

    response = minimal_application(github_push.router).post(
        "/api/push-review", json={**_BOJ_ARGUMENTS, "description": " \n "}
    )

    assert response.status_code == 502
    assert pushed == []


def test_push_review_bundle_stored_statement_markers_restore_three_readme_sections(monkeypatch):
    """재푸시는 problem_statement 하나만 갖고 있어서, 쪼개지 않으면 ## 입력·## 출력 이 사라진다.

    백필·스크래핑이 만든 본문은 【문제】/【입력】/【출력】 을 한 덩어리로 묶고 있다.
    """
    stored = "【문제】\n두 정수 A와 B.\n\n【입력】\n첫 줄에 A와 B.\n\n【출력】\nA+B."
    monkeypatch.setattr(repository_upload.api_client, "get_boj_problem_sections", lambda *args, **kwargs: None)
    pushed = _install_github_doubles(monkeypatch, _return_readme_sha)

    repository_upload.push_review_bundle("owner/repo", "token", description=stored, **_BOJ_ARGUMENTS)

    readme = pushed[0][0]["content"]
    assert "## 문제 설명\n\n두 정수 A와 B.\n" in readme
    assert "## 입력\n\n첫 줄에 A와 B.\n" in readme
    assert "## 출력\n\nA+B.\n" in readme
    assert "【입력】" not in readme
