"""db.github_settings 의 덮어쓰기 규칙과 빈 토큰 판정."""

import db


def test_save_github_settings_empty_target_repository_keeps_existing_repository():
    db.save_github_settings("tok", "user", "owner/repo")
    db.save_github_settings("tok2", "user2", "")

    assert db.get_github_settings() == {
        "access_token": "tok2",
        "github_username": "user2",
        "target_repository": "owner/repo",
    }


def test_get_github_settings_empty_access_token_returns_none():
    db.save_github_settings("", "user", "owner/repo")

    assert db.get_github_settings() is None
