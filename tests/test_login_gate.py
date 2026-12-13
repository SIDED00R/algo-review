"""로그인 게이트 — 세션 쿠키 서명·만료·허용 목록, 미로그인 요청 차단, Cloud Run 설정 누락."""

import pytest

import login_gate
from login_gate import SESSION_COOKIE, make_session, session_email

_EMAIL = "me@gmail.com"


@pytest.fixture
def login_on(monkeypatch):
    monkeypatch.setattr(login_gate.settings, "google_client_id", "cid")
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "secret")
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", f" {_EMAIL.upper()} , other@gmail.com")
    monkeypatch.setattr(login_gate.settings, "application_url", "https://app.example")


def test_session_email_fresh_session_returns_email(login_on):
    assert session_email(make_session(_EMAIL)) == _EMAIL


@pytest.mark.parametrize("value", ["a.b", "메일.1.서명"], ids=["malformed", "non_ascii"])
def test_session_email_invalid_value_returns_none(login_on, value):
    """비ASCII 값이 compare_digest 에 닿으면 TypeError 가 500 으로 샌다."""
    assert session_email(value) is None


def test_session_email_forged_expiry_returns_none(login_on):
    encoded, _, signature = make_session(_EMAIL).split(".")

    assert session_email(f"{encoded}.9999999999.{signature}") is None


def test_session_email_past_expiry_returns_none(login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.time, "time", lambda: 10**12)

    assert session_email(session) is None


def test_session_email_email_removed_from_allow_list_returns_none(login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", "other@gmail.com")

    assert session_email(session) is None


def test_session_email_rotated_secret_returns_none(login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "rotated")

    assert session_email(session) is None


def _no_redirect(client):
    client.follow_redirects = False
    return client


def test_login_gate_signed_out_shell_redirects_to_application_url_login(client, login_on):
    r = _no_redirect(client).get("/")

    # 요청이 들어온 호스트가 아니라 APPLICATION_URL 로 보낸다(콜백이 APPLICATION_URL 로 오므로 state 쿠키도 그 호스트에).
    assert r.status_code == 307
    assert r.headers["location"] == "https://app.example/auth/google"


def test_login_gate_signed_out_api_request_returns_401(client, login_on):
    assert _no_redirect(client).get("/api/stats?platform=boj").status_code == 401


def test_login_gate_signed_in_request_reaches_app(client, login_on):
    c = _no_redirect(client)
    c.cookies.set(SESSION_COOKIE, make_session(_EMAIL))

    r = c.get("/")

    assert r.status_code == 200
    assert "<html" in r.text.lower()


def test_login_gate_cloud_run_without_login_settings_returns_503(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "algo-review")

    assert _no_redirect(client).get("/api/stats?platform=boj").status_code == 503


def test_login_gate_cloud_run_http_application_url_blocks_signed_in_request(client, login_on, monkeypatch):
    """APPLICATION_URL 이 기본값(http://localhost:8080)이면 콜백이 localhost 로 간다 — 세션이 있어도 막는다."""
    monkeypatch.setenv("K_SERVICE", "algo-review")
    monkeypatch.setattr(login_gate.settings, "application_url", "http://localhost:8080")
    c = _no_redirect(client)
    c.cookies.set(SESSION_COOKIE, make_session(_EMAIL))

    assert c.get("/api/stats?platform=boj").status_code == 503
