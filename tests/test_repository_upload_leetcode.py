"""GitHub 에 커밋하는 LeetCode 풀이 파일 경로."""

import clients as api_client
from routes import repository_upload


def test_push_review_bundle_leetcode_commits_readme_and_sql_file_to_difficulty_folder(monkeypatch):
    pushed_paths = []

    def _push(repository, token, files, commit_message):
        pushed_paths.extend(file["path"] for file in files)
        return True

    monkeypatch.setattr(api_client, "push_files_to_github", _push)

    repository_upload.push_review_bundle(
        "u/r",
        "t",
        platform="leetcode",
        problem_reference="combine-two-tables",
        title="Combine Two Tables",
        tier_name="LeetCode Easy",
        tags=["Database"],
        language="MySQL",
        code="SELECT 1",
        description="테이블 설명",
    )

    assert pushed_paths == [
        "LeetCode/Easy/combine-two-tables. Combine Two Tables/README.md",
        "LeetCode/Easy/combine-two-tables. Combine Two Tables/combine-two-tables.sql",
    ]
