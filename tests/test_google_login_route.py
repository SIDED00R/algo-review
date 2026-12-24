"""구글 로그인 흐름 — state 쿠키, 콜백 검증(state·ID 토큰·이메일 인증·허용 목록), 세션 쿠키."""

import time
from urllib.parse import parse_qs, parse_qsl, urlparse

import httpx2
import pytest
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

import login_gate
from login_gate import SESSION_COOKIE
from routes import google_login

_EMAIL = "you@gmail.com"
_DISCOVERY_PATH = "/.well-known/openid-configuration"
_GOOGLE_KEY = RSAKey.generate_key(2048, {"kid": "k1"})


class _FakeGoogle:
    """구글 대역. id_token_claims 를 서명해 돌려주고, 토큰 요청 본문을 token_requests 에 남긴다."""

    def __init__(self) -> None:
        self.id_token_claims: dict = {}
        self.token_requests: list[dict] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        if request.url.path == _DISCOVERY_PATH:
            return httpx2.Response(
                200,
                json={
                    "issuer": "https://accounts.google.com",
                    "authorization_endpoint": "https://accounts.google.com/o/oauth2/v2/auth",
                    "token_endpoint": "https://oauth2.googleapis.com/token",
                    "jwks_uri": "https://www.googleapis.com/oauth2/v3/certs",
                    "id_token_signing_alg_values_supported": ["RS256"],
                },
            )
        if request.url.path == "/oauth2/v3/certs":
            return httpx2.Response(200, json=KeySet([_GOOGLE_KEY]).as_dict(private=False))
        self.token_requests.append(dict(parse_qsl(request.content.decode())))
        id_token = jwt.encode({"alg": "RS256", "kid": "k1"}, self.id_token_claims, _GOOGLE_KEY)
        return httpx2.Response(200, json={"access_token": "at", "token_type": "Bearer", "id_token": id_token})


@pytest.fixture
def fake_google(monkeypatch):
    fake = _FakeGoogle()
    monkeypatch.setattr(google_login.google, "client_id", "cid")
    monkeypatch.setattr(google_login.google, "client_secret", "secret")
    monkeypatch.setattr(google_login.google, "server_metadata", {})
    monkeypatch.setitem(google_login.google.client_kwargs, "transport", httpx2.MockTransport(fake.handle))
    return fake


@pytest.fixture
def login_settings(monkeypatch):
    monkeypatch.setattr(login_gate.settings, "google_client_id", "cid")
    monkeypatch.setattr(login_gate.settings, "google_client_secret", "secret")
    monkeypatch.setattr(login_gate.settings, "login_allowed_emails", _EMAIL)
    monkeypatch.setattr(login_gate.settings, "application_url", "https://app.example")


@pytest.fixture
def login_client(minimal_application, login_settings, fake_google):
    client = minimal_application(google_login.router, follow_redirects=False, base_url="https://app.example")
    google_login.add_login_state_cookie(client.app)
    return client


def _start_login(client) -> dict[str, str]:
    """로그인을 시작해 state 쿠키를 받고, 구글로 보낸 인가 요청의 쿼리를 돌려준다."""
    location = client.get("/auth/google").headers["location"]
    return {name: values[0] for name, values in parse_qs(urlparse(location).query).items()}


def _build_claims(issued_nonce: str, **overrides) -> dict:
    return {
        "iss": "https://accounts.google.com",
        "sub": "1",
        "aud": "cid",
        "iat": int(time.time()),
        "exp": int(time.time()) + 3600,
        "nonce": issued_nonce,
        "email": _EMAIL,
        "email_verified": True,
        **overrides,
    }


def _finish_login(client, state: str):
    return client.get("/auth/google/callback", params={"code": "c", "state": state})


def test_google_callback_mismatched_state_returns_400_without_session(login_client, fake_google):
    _start_login(login_client)

    response = _finish_login(login_client, "s2")

    assert response.status_code == 400
    assert SESSION_COOKIE not in response.cookies
    assert fake_google.token_requests == []


def test_google_callback_allowed_verified_email_sets_secure_session_cookie(login_client, fake_google):
    query = _start_login(login_client)
    fake_google.id_token_claims = _build_claims(query["nonce"])

    response = _finish_login(login_client, query["state"])

    session_cookie = response.headers.get_list("set-cookie")[0]
    assert session_cookie.startswith(f"{SESSION_COOKIE}=")
    assert "HttpOnly" in session_cookie
    assert "SameSite=lax" in session_cookie
    assert "Secure" in session_cookie


@pytest.mark.parametrize(
    "overrides",
    [{"email": "stranger@gmail.com"}, {"email_verified": False}],
    ids=["not_allowed", "unverified"],
)
def test_google_callback_unallowed_or_unverified_account_returns_403(login_client, fake_google, overrides):
    query = _start_login(login_client)
    fake_google.id_token_claims = _build_claims(query["nonce"], **overrides)

    response = _finish_login(login_client, query["state"])

    assert response.status_code == 403
    assert SESSION_COOKIE not in response.cookies


def test_google_callback_id_token_for_other_client_returns_502(login_client, fake_google):
    query = _start_login(login_client)
    fake_google.id_token_claims = _build_claims(query["nonce"], aud="other")

    response = _finish_login(login_client, query["state"])

    assert response.status_code == 502
    assert SESSION_COOKIE not in response.cookies
