"""/api/import-sources/run — 하루 한 번만 가져오는 것, 한 계정의 실패가 나머지를 막지 않는 것."""

from datetime import datetime
from types import SimpleNamespace

import pytest

import clients as api_client
import db
from routes import import_sources

_RUN_URL = "/api/import-sources/run"


@pytest.fixture
def leetcode_without_submissions(monkeypatch):
    """LeetCode 제출 목록 대역. 어느 계정이든 비어 있다."""
    monkeypatch.setattr(api_client, "get_leetcode_user_submissions", lambda username, count, session: [])


@pytest.fixture
def set_now(monkeypatch, at_time):
    """하루가 지났는지 보는 시각과 저장되는 시각을 함께 정한다. 인자는 UTC 벽시계다."""

    def _apply(iso):
        at_time(iso)
        now = datetime.fromisoformat(iso)
        monkeypatch.setattr(import_sources, "datetime", SimpleNamespace(now=lambda tz: now.replace(tzinfo=tz)))

    return _apply


def test_run_due_imports_second_run_within_a_day_skips_account(
    minimal_application, leetcode_without_submissions, set_now
):
    client = minimal_application(import_sources.router)
    set_now("2026-01-01T00:00:00")
    db.save_import_source("leetcode", "me", 20)

    set_now("2026-01-02T12:00:00")
    first = client.post(_RUN_URL)
    set_now("2026-01-03T11:59:00")
    second = client.post(_RUN_URL)

    assert first.json() == {"results": [{"platform": "leetcode", "imported_count": 0, "error": ""}]}
    assert second.json() == {"results": []}


def _refuse_handle(handle):
    raise ValueError("handle not found")


def test_run_due_imports_failed_account_keeps_others(
    minimal_application, leetcode_without_submissions, monkeypatch, at_time
):
    monkeypatch.setattr(api_client, "get_codeforces_user_information", _refuse_handle)
    at_time("2026-01-01T00:00:00")
    db.save_import_source("codeforces", "me", 200)
    db.save_import_source("leetcode", "you", 20)

    response = minimal_application(import_sources.router).post(_RUN_URL)

    assert response.json() == {
        "results": [
            {"platform": "codeforces", "imported_count": 0, "error": "handle not found"},
            {"platform": "leetcode", "imported_count": 0, "error": ""},
        ]
    }
    assert [bool(source["last_error"]) for source in db.get_import_sources()] == [True, False]
