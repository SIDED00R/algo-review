"""로그인 게이트 — 세션 쿠키 서명·만료·허용 목록, 미로그인 요청 차단, Cloud Run 설정 누락."""

import pytest

import login_gate
from login_gate import SESSION_COOKIE, get_session_email, make_session

_EMAIL = "me@gmail.com"


@pytest.fixture
def login_on(monkeypatch):
    monkeypatch.setattr(login_gate.settings, "google_client_id", "cid")
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "secret")
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", f" {_EMAIL.upper()} , other@gmail.com")
    monkeypatch.setattr(login_gate.settings, "application_url", "https://app.example")


def test_get_session_email_fresh_session_returns_email(login_on):
    assert get_session_email(make_session(_EMAIL)) == _EMAIL


@pytest.mark.parametrize("value", ["a.b", "메일.1.서명"], ids=["malformed", "non_ascii"])
def test_get_session_email_invalid_value_returns_none(login_on, value):
    """비ASCII 값이 compare_digest 에 닿으면 TypeError 가 500 으로 샌다."""
    assert get_session_email(value) is None


def test_get_session_email_forged_expiry_returns_none(login_on):
    encoded, _, signature = make_session(_EMAIL).split(".")

    assert get_session_email(f"{encoded}.9999999999.{signature}") is None


def test_get_session_email_past_expiry_returns_none(login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.time, "time", lambda: 10**12)

    assert get_session_email(session) is None


def test_get_session_email_email_removed_from_allow_list_returns_none(login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", "other@gmail.com")

    assert get_session_email(session) is None


def test_get_session_email_rotated_secret_returns_none(login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "rotated")

    assert get_session_email(session) is None


def _disable_redirects(client):
    client.follow_redirects = False
    return client


def test_login_gate_signed_out_shell_redirects_to_application_url_login(client, login_on):
    response = _disable_redirects(client).get("/")

    # 요청이 들어온 호스트가 아니라 APPLICATION_URL 로 보낸다(콜백이 APPLICATION_URL 로 오므로 state 쿠키도 그 호스트에).
    assert response.status_code == 307
    assert response.headers["location"] == "https://app.example/auth/google"


@pytest.mark.parametrize(
    "path",
    [
        "/api/stats?platform=boj",
        "/auth/github/status",
        "/auth/github/callback",
        "/health/",
        "/api/execute/",
        "/auth/google/x",
        "/static",
        "/staticx/js/tabs.js",
        "/openapi.json",
    ],
)
def test_login_gate_signed_out_path_outside_public_list_returns_401(client, login_on, path):
    """공개 경로는 정확히 일치할 때만, 정적 자산은 `/static/` 아래만 연다. 접두어로 넓히면 그 아래가 로그인 없이 열린다."""
    assert _disable_redirects(client).get(path).status_code == 401


def test_login_gate_signed_in_request_reaches_application(client, login_on):
    signed_in_client = _disable_redirects(client)
    signed_in_client.cookies.set(SESSION_COOKIE, make_session(_EMAIL))

    response = signed_in_client.get("/")

    assert response.status_code == 200
    assert "<html" in response.text.lower()


def test_login_gate_cloud_run_without_login_settings_returns_503(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "algo-review")

    assert _disable_redirects(client).get("/api/stats?platform=boj").status_code == 503


def test_login_gate_cloud_run_http_application_url_blocks_signed_in_request(client, login_on, monkeypatch):
    """APPLICATION_URL 이 기본값(http://localhost:8080)이면 콜백이 localhost 로 간다 — 세션이 있어도 막는다."""
    monkeypatch.setenv("K_SERVICE", "algo-review")
    monkeypatch.setattr(login_gate.settings, "application_url", "http://localhost:8080")
    signed_in_client = _disable_redirects(client)
    signed_in_client.cookies.set(SESSION_COOKIE, make_session(_EMAIL))

    assert signed_in_client.get("/api/stats?platform=boj").status_code == 503
