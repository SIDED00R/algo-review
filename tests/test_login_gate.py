"""로그인 게이트 — 세션 쿠키 서명·만료·허용 목록, 미로그인 요청 차단, Cloud Run 설정 누락."""

import pytest

import login_gate
from login_gate import SESSION_COOKIE, make_session

_EMAIL = "me@gmail.com"


@pytest.fixture
def login_on(monkeypatch):
    monkeypatch.setattr(login_gate.settings, "google_client_id", "cid")
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "secret")
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", f" {_EMAIL.upper()} , other@gmail.com")
    monkeypatch.setattr(login_gate.settings, "application_url", "https://app.example")


def _get_status_with_session(client, session: str) -> int:
    """그 세션 쿠키로 로그인이 필요한 경로를 연 상태 코드. 비ASCII 값도 실으려고 헤더를 bytes 로 보낸다."""
    cookie = f"{SESSION_COOKIE}={session}".encode()
    return client.get("/auth/github/status", headers={"cookie": cookie}).status_code


def test_login_gate_valid_session_opens_protected_path(client, login_on):
    assert _get_status_with_session(client, make_session(_EMAIL)) == 200


@pytest.mark.parametrize("session", ["a.b", "메일.1.서명"], ids=["malformed", "non_ascii"])
def test_login_gate_invalid_session_value_returns_401(client, login_on, session):
    """비ASCII 값이 compare_digest 에 닿으면 TypeError 가 500 으로 샌다."""
    assert _get_status_with_session(client, session) == 401


def test_login_gate_forged_expiry_returns_401(client, login_on):
    encoded, _, signature = make_session(_EMAIL).split(".")

    assert _get_status_with_session(client, f"{encoded}.9999999999.{signature}") == 401


def test_login_gate_past_expiry_returns_401(client, login_on, monkeypatch):
    with monkeypatch.context() as patch:
        patch.setattr(login_gate.time, "time", lambda: 0)
        session = make_session(_EMAIL)

    assert _get_status_with_session(client, session) == 401


def test_login_gate_email_removed_from_allow_list_returns_401(client, login_on, monkeypatch):
    session = make_session(_EMAIL)
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", "other@gmail.com")

    assert _get_status_with_session(client, session) == 401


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


def test_login_gate_cloud_run_without_login_settings_returns_503(client, monkeypatch):
    monkeypatch.setenv("K_SERVICE", "algo-review")

    assert _disable_redirects(client).get("/api/stats?platform=boj").status_code == 503
