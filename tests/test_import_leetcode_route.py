"""/api/import-leetcode — 가져온 풀이의 GitHub 커밋 경로와, 이미 가져온 문제를 다시 커밋하지 않는 것."""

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
    "problem_url": "https://leetcode.com/problems/two-sum/",
}
_IMPORT_TO_GITHUB = {"username": "me", "github_repository": "u/r", "github_token": "t"}


@pytest.fixture
def github_pushes(monkeypatch):
    """LeetCode 제출 목록(_SUBMISSION 하나)과 GitHub 커밋 대역. 커밋한 파일 경로를 차례로 남긴다."""
    pushed_paths = []

    def _push(repository, token, path, content, commit_message):
        pushed_paths.append(path)
        return True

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
