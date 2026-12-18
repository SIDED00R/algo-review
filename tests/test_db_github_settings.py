"""db.github_settings 의 빈 토큰 판정."""

import db


def test_get_github_settings_empty_access_token_returns_none():
    db.save_github_settings("", "user", "owner/repo")

    assert db.get_github_settings() is None
