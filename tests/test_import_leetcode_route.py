"""/api/import-leetcode — 커밋 경로, 저장소와 토큰의 짝 검사, 이미 가져온 문제를 다시 커밋하지 않는 것."""

import pytest

import clients as api_client
import db
from routes import import_leetcode

_SUBMISSION = {
    "problem_reference": "two-sum",
    "problem_id": 1,
    "title": "Two Sum",
    "tier": 1,
    "tier_name": "LeetCode Easy",
    "tags": ["Array"],
    "language": "Python 3",
    "code": "print(1)",
    "solved_at": "2026-01-01T00:00:00+00:00",
    "problem_url": "https://leetcode.com/problems/two-sum/",
}
_IMPORT_TO_GITHUB = {"username": "me", "github_repository": "u/r", "github_token": "t"}


@pytest.fixture
def github_pushes(monkeypatch):
    """LeetCode 제출 목록(_SUBMISSION 하나)과 GitHub 커밋 대역. 저장소에는 아직 이 문제의 README 가 없다.
    커밋한 파일 경로를 차례로 남긴다."""
    pushed_paths = []

    def _push(repository, token, path, content, commit_message):
        pushed_paths.append(path)
        return True

    monkeypatch.setattr(api_client, "get_github_file_sha", lambda repository, path, token: None)
    monkeypatch.setattr(api_client, "push_file_to_github", _push)
    monkeypatch.setattr(
        api_client, "get_leetcode_user_submissions", lambda username, count=20, session=None: [_SUBMISSION]
    )
    return pushed_paths


def test_api_import_leetcode_with_github_target_commits_solution_to_difficulty_folder(
    minimal_application, github_pushes
):
    minimal_application(import_leetcode.router).post("/api/import-leetcode", json=_IMPORT_TO_GITHUB)

    assert github_pushes == ["LeetCode/Easy/two-sum. Two Sum/README.md", "LeetCode/Easy/two-sum. Two Sum/two-sum.py"]


def test_api_import_leetcode_repository_without_token_returns_400_without_commit(minimal_application, github_pushes):
    """저장소만 받고 토큰을 저장된 것으로 채우면 저장된 토큰(scope=repo)이 요청자가 고른 저장소에 커밋한다."""
    db.save_github_settings("saved-token", "me", "me/solutions")

    response = minimal_application(import_leetcode.router).post(
        "/api/import-leetcode", json={"username": "me", "github_repository": "other/repo"}
    )

    assert response.status_code == 400
    assert github_pushes == []


def test_api_import_leetcode_already_imported_problem_is_not_committed_again(minimal_application, github_pushes):
    db.save_solved_problem(
        problem_id=1,
        title="Two Sum",
        tier=1,
        tags=["Array"],
        code="old",
        language="Python 3",
        platform="leetcode",
        problem_reference="two-sum",
        tier_name="LeetCode Easy",
    )

    minimal_application(import_leetcode.router).post("/api/import-leetcode", json=_IMPORT_TO_GITHUB)

    assert github_pushes == []


def test_api_import_leetcode_readme_already_in_repository_not_committed(
    minimal_application, github_pushes, monkeypatch
):
    """가져오기는 문제 설명 없이 README 를 만든다. DB 에 없어도 저장소에 있는 문제(DB 초기화, 다른 도구로 올림)의
    README 를 덮으면 이미 올린 문제 설명과 리뷰가 지워진다."""
    monkeypatch.setattr(api_client, "get_github_file_sha", lambda repository, path, token: "sha123")

    minimal_application(import_leetcode.router).post("/api/import-leetcode", json=_IMPORT_TO_GITHUB)

    assert github_pushes == []
