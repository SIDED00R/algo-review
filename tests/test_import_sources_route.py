"""/api/import-sources/run — 하루 한 번만 가져오는 것, 한 계정의 실패가 나머지를 막지 않는 것."""

from datetime import UTC, datetime

import pytest

import clients as api_client
import db
from routes import import_sources

_RUN_URL = "/api/import-sources/run"


@pytest.fixture
def imported_accounts(monkeypatch):
    """LeetCode 제출 목록 대역. 조회한 계정을 차례로 남긴다."""
    accounts = []

    def list_no_submissions(username, count, session):
        accounts.append(username)
        return []

    monkeypatch.setattr(api_client, "get_leetcode_user_submissions", list_no_submissions)
    return accounts


def test_run_due_imports_second_run_within_a_day_skips_account(minimal_application, imported_accounts, at_time):
    client = minimal_application(import_sources.router)
    at_time("2026-01-01T00:00:00")
    db.save_import_source("leetcode", "me", 20)
    at_time(datetime.now(UTC).replace(tzinfo=None).isoformat())

    client.post(_RUN_URL)
    response = client.post(_RUN_URL)

    assert imported_accounts == ["me"]
    assert response.json() == {"results": []}


def test_run_due_imports_failed_account_keeps_others(minimal_application, imported_accounts, monkeypatch, at_time):
    def refuse(handle):
        raise ValueError("handle not found")

    monkeypatch.setattr(api_client, "get_codeforces_user_information", refuse)
    at_time("2026-01-01T00:00:00")
    db.save_import_source("codeforces", "me", 200)
    db.save_import_source("leetcode", "you", 20)

    minimal_application(import_sources.router).post(_RUN_URL)

    assert imported_accounts == ["you"]
    assert [bool(source["last_error"]) for source in db.get_import_sources()] == [True, False]
