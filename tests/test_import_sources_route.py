"""/api/import-sources/run — 하루 한 번만 가져오는 것, 한 계정의 실패가 나머지를 막지 않는 것, 키가 새지 않는 것."""

from datetime import UTC, datetime

import pytest

import db
from routes import import_sources

_RUN_URL = "/api/import-sources/run"


@pytest.fixture
def imported_accounts(monkeypatch):
    """가져오기 대역. 부른 계정을 차례로 남긴다."""
    accounts = []

    def import_history(request):
        accounts.append(getattr(request, "handle", None) or request.username)
        return {"imported": 2}

    monkeypatch.setattr(import_sources, "import_codeforces_history", import_history)
    monkeypatch.setattr(import_sources, "import_leetcode_history", import_history)
    return accounts


def test_run_due_imports_second_run_within_a_day_skips_account(minimal_application, imported_accounts, at_time):
    client = minimal_application(import_sources.router)
    at_time("2026-01-01T00:00:00")
    db.save_import_source("codeforces", "me", 200)
    at_time(datetime.now(UTC).replace(tzinfo=None).isoformat())

    client.post(_RUN_URL)
    response = client.post(_RUN_URL)

    assert imported_accounts == ["me"]
    assert response.json() == {"results": []}


def test_run_due_imports_failed_account_keeps_others_and_hides_exception_text(
    minimal_application, imported_accounts, monkeypatch, at_time
):
    """Codeforces 서명 요청의 예외 원문에는 키가 든 URL 이 실린다. 계정에 남기는 이유는 화면에 그대로 나온다."""

    def fail(request):
        raise RuntimeError("https://codeforces.com/api/user.status?apiKey=secret")

    monkeypatch.setattr(import_sources, "import_codeforces_history", fail)
    at_time("2026-01-01T00:00:00")
    db.save_import_source("codeforces", "me", 200)
    db.save_import_source("leetcode", "you", 20)

    response = minimal_application(import_sources.router).post(_RUN_URL)

    assert imported_accounts == ["you"]
    assert "secret" not in response.text
    assert "secret" not in str(db.get_import_sources())
    assert [bool(source["last_error"]) for source in db.get_import_sources()] == [True, False]
