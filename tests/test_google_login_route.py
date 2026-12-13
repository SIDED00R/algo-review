"""구글 로그인 흐름 — state 쿠키, 콜백 검증(state·이메일 인증·허용 목록), ID 토큰 클레임 검사."""

import base64
import json
from urllib.parse import parse_qs, urlparse

import pytest

import login_gate
from clients import google_oauth
from login_gate import SESSION_COOKIE, get_session_email
from routes import google_login

# 13바이트 — base64 로 바꾸면 패딩(=)이 붙는 길이라 쿠키 값의 따옴표 여부를 가린다.
_EMAIL = "you@gmail.com"


@pytest.fixture
def login_on(monkeypatch):
    monkeypatch.setattr(login_gate.settings, "google_client_id", "cid")
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "secret")
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", _EMAIL)
    monkeypatch.setattr(login_gate.settings, "application_url", "https://app.example")


@pytest.fixture
def login_client(minimal_application):
    return minimal_application(google_login.router, follow_redirects=False)


def test_google_login_start_sets_http_only_state_cookie_matching_redirect_state(login_client, login_on):
    response = login_client.get("/auth/google")

    state = parse_qs(urlparse(response.headers["location"]).query)["state"][0]
    cookie = response.headers["set-cookie"]
    assert cookie.startswith(f"google_oauth_state={state};")
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    assert "Secure" in cookie


def test_google_callback_cloud_run_http_application_url_returns_503(login_client, login_on, monkeypatch):
    """APPLICATION_URL 은 콜백 주소와 쿠키 Secure 판정의 기준이다 — Cloud Run 에서 https 가 아니면 콜백을 막는다."""
    monkeypatch.setenv("K_SERVICE", "algo-review")
    monkeypatch.setattr(login_gate.settings, "application_url", "http://localhost:8080")

    assert login_client.get("/auth/google/callback").status_code == 503


def _request_callback(client, state="s1"):
    client.cookies.set("google_oauth_state", "s1")
    return client.get("/auth/google/callback", params={"code": "c", "state": state})


def _fail_on_exchange(*args):
    pytest.fail("state 검증에 실패했는데 토큰 교환을 요청했다")


@pytest.mark.parametrize("state", ["s2", "상태"], ids=["mismatch", "non_ascii"])
def test_google_callback_invalid_state_returns_400_without_session(login_client, login_on, monkeypatch, state):
    """비ASCII state 가 compare_digest 에 닿으면 TypeError 가 500 으로 샌다."""
    monkeypatch.setattr(google_login.api_client, "exchange_google_code", _fail_on_exchange)

    response = _request_callback(login_client, state)

    assert response.status_code == 400
    assert SESSION_COOKIE not in response.headers.get("set-cookie", "")


def test_google_callback_non_ascii_state_cookie_returns_400(login_client, login_on):
    """쿠키는 8진 이스케이프로 비ASCII 가 된다 — compare_digest 의 TypeError 가 500 으로 새면 안 된다."""
    response = login_client.get(
        "/auth/google/callback", params={"code": "c", "state": "s1"}, headers={"cookie": 'google_oauth_state="\\351"'}
    )

    assert response.status_code == 400


def test_google_callback_allowed_verified_email_sets_secure_session_cookie(login_client, login_on, monkeypatch):
    exchanges = []
    monkeypatch.setattr(
        google_login.api_client,
        "exchange_google_code",
        lambda *args: exchanges.append(args) or {"email": "You@Gmail.com", "email_verified": True},
    )

    response = _request_callback(login_client)

    assert response.status_code == 307
    assert response.headers["location"] == "/"
    assert exchanges == [("c", "cid", "secret", "https://app.example/auth/google/callback")]
    session = response.cookies.get(SESSION_COOKIE)
    assert get_session_email(session) == _EMAIL
    session_cookie = response.headers.get_list("set-cookie")[0]
    assert session_cookie.startswith(f"{SESSION_COOKIE}={session};")
    assert "HttpOnly" in session_cookie
    assert "SameSite=lax" in session_cookie
    assert "Secure" in session_cookie


@pytest.mark.parametrize(
    "claims",
    [{"email": "stranger@gmail.com", "email_verified": True}, {"email": _EMAIL, "email_verified": False}],
    ids=["not_allowed", "unverified"],
)
def test_google_callback_unallowed_or_unverified_account_returns_403(login_client, login_on, monkeypatch, claims):
    monkeypatch.setattr(google_login.api_client, "exchange_google_code", lambda *args: claims)

    response = _request_callback(login_client)

    assert response.status_code == 403
    assert SESSION_COOKIE not in response.headers.get("set-cookie", "")


def _build_id_token(claims: dict) -> str:
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip("=")
    return f"header.{body}.signature"


def _fake_token_endpoint(monkeypatch, payload: dict) -> list:
    """구글 토큰 엔드포인트 대역. 보낸 (url, data) 를 담는 목록을 돌려준다."""
    sent = []

    class _Response:
        def raise_for_status(self):
            pass

        def json(self):
            return payload

    def _post(url, data, timeout):
        sent.append((url, data))
        return _Response()

    monkeypatch.setattr(google_oauth.requests, "post", _post)
    return sent


_GOOD = {
    "iss": "https://accounts.google.com",
    "aud": "cid",
    "exp": 4_102_444_800,
    "email": _EMAIL,
    "email_verified": True,
}


def test_exchange_google_code_token_response_returns_id_token_claims(monkeypatch):
    sent = _fake_token_endpoint(monkeypatch, {"id_token": _build_id_token(_GOOD)})

    claims = google_oauth.exchange_google_code("code", "cid", "sec", "https://app/cb")

    assert claims == _GOOD
    assert sent == [
        (
            "https://oauth2.googleapis.com/token",
            {
                "code": "code",
                "client_id": "cid",
                "client_secret": "sec",
                "redirect_uri": "https://app/cb",
                "grant_type": "authorization_code",
            },
        )
    ]


@pytest.mark.parametrize(
    "override", [{"aud": "other"}, {"iss": "https://evil.example"}, {"exp": 1}], ids=["aud", "iss", "exp"]
)
def test_exchange_google_code_foreign_or_expired_token_raises(monkeypatch, override):
    _fake_token_endpoint(monkeypatch, {"id_token": _build_id_token({**_GOOD, **override})})

    with pytest.raises(ValueError):
        google_oauth.exchange_google_code("code", "cid", "sec", "https://app/cb")


def test_exchange_google_code_response_without_id_token_raises(monkeypatch):
    _fake_token_endpoint(monkeypatch, {})

    with pytest.raises(ValueError):
        google_oauth.exchange_google_code("code", "cid", "sec", "https://app/cb")
