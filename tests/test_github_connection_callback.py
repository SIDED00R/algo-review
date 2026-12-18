"""GitHub OAuth 콜백. 다시 연결하면 이전 저장소를 비우고, 실패해도 500 이 아니라 리다이렉트이며 토큰을 로그에 남기지 않는다.

compare_digest 는 non-ASCII str 에 TypeError 를 던진다 — state 쿼리와 oauth_nonce 쿠키는
요청자가 정하는 임의 문자열이라 그대로 넣으면 500 이 샌다. 이 경로의 정상 실패는 리다이렉트다.
"""

from urllib.parse import parse_qs, urlparse

import pytest
from conftest import IS_POSTGRES
from sqlalchemy import event

import db
from db.connection import get_engine
from routes import github_connection


@pytest.fixture
def minimal_client(minimal_application):
    return minimal_application(github_connection.router)


def _make_connection_read_only(dbapi_connection, connection_record):
    dbapi_connection.execute("PRAGMA query_only = ON")


@pytest.mark.skipif(IS_POSTGRES, reason="쓰기 실패를 sqlite 의 PRAGMA query_only 로 만든다")
def test_github_callback_database_write_failure_token_not_logged(minimal_client, monkeypatch, caplog):
    """SQLAlchemy 는 기본으로 예외 문자열에 바인딩 값을 싣고 콜백은 그 예외를 traceback 째 남긴다. 엔진이 가리지 않으면 토큰(scope=repo)이 로그에 남는다."""
    monkeypatch.setattr(github_connection.settings, "github_client_id", "client-id")
    monkeypatch.setattr(github_connection.settings, "application_url", "http://localhost:8080")
    monkeypatch.setattr(
        github_connection.api_client, "exchange_github_code", lambda code, client_id, client_secret: "gho_secret-token"
    )
    monkeypatch.setattr(github_connection.api_client, "get_github_user", lambda token: {"login": "bob"})
    event.listen(get_engine(), "connect", _make_connection_read_only)
    start = minimal_client.get("/auth/github", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]

    response = minimal_client.get("/auth/github/callback", params={"code": "x", "state": state}, follow_redirects=False)

    assert "github=error" in response.headers["location"]
    assert "INSERT INTO github_settings" in caplog.text
    assert "gho_secret-token" not in caplog.text


def test_github_callback_reconnect_as_another_account_clears_target_repository(minimal_client, monkeypatch):
    """이전 계정이 고른 저장소가 남으면 새 계정의 토큰(scope=repo)이 그 저장소로 push 한다."""
    db.save_github_settings("token-alice", "alice", "alice/solutions")
    monkeypatch.setattr(github_connection.settings, "github_client_id", "client-id")
    monkeypatch.setattr(
        github_connection.api_client, "exchange_github_code", lambda code, client_id, client_secret: "token-bob"
    )
    monkeypatch.setattr(github_connection.api_client, "get_github_user", lambda token: {"login": "bob"})
    start = minimal_client.get("/auth/github", follow_redirects=False)
    state = parse_qs(urlparse(start.headers["location"]).query)["state"][0]

    minimal_client.get("/auth/github/callback", params={"code": "x", "state": state}, follow_redirects=False)

    assert minimal_client.get("/auth/github/status").json() == {
        "connected": True,
        "username": "bob",
        "target_repository": "",
    }


def test_github_callback_non_ascii_state_signature_redirects_with_error(minimal_client):
    nonce = "abc123"
    state = f"{nonce}.9999999999.시그니처"

    response = minimal_client.get(
        "/auth/github/callback",
        params={"code": "x", "state": state},
        cookies={"oauth_nonce": nonce},
        follow_redirects=False,
    )

    assert response.status_code == 307
    assert "github=error" in response.headers["location"]


def test_github_callback_non_ascii_nonce_cookie_redirects_with_error(minimal_client):
    response = minimal_client.get(
        "/auth/github/callback",
        params={"code": "x", "state": "abc123.9999999999.signature"},
        headers={"cookie": 'oauth_nonce="\\351"'},
        follow_redirects=False,
    )

    assert response.status_code == 307
    assert "github=error" in response.headers["location"]
