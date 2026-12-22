"""구글 로그인 흐름 — state 쿠키, 콜백 검증(state·ID 토큰·이메일 인증·허용 목록), 세션 쿠키."""

import time
from urllib.parse import parse_qs, parse_qsl, urlparse

import httpx2
import pytest
from joserfc import jwt
from joserfc.jwk import KeySet, RSAKey

import login_gate
from login_gate import SESSION_COOKIE, get_session_email
from routes import google_login

# 13바이트 — base64 로 바꾸면 패딩(=)이 붙는 길이라 쿠키 값의 따옴표 여부를 가린다.
_EMAIL = "you@gmail.com"
_DISCOVERY_PATH = "/.well-known/openid-configuration"
_GOOGLE_KEY = RSAKey.generate_key(2048, {"kid": "k1"})
_FOREIGN_KEY = RSAKey.generate_key(2048, {"kid": "k1"})


class _FakeGoogle:
    """구글 대역. id_token_claims 를 signing_key 로 서명해 돌려주고, 토큰 요청 본문을 token_requests 에 남긴다.

    failures 에 경로별 응답이나 예외를 넣으면 그 경로는 그것으로 답한다.
    """

    def __init__(self) -> None:
        self.id_token_claims: dict | None = None
        self.signing_key = _GOOGLE_KEY
        self.token_requests: list[dict] = []
        self.failures: dict[str, httpx2.Response | Exception] = {}

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        failure = self.failures.get(request.url.path)
        if isinstance(failure, Exception):
            raise failure
        if failure is not None:
            return failure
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
        payload = {"access_token": "at", "token_type": "Bearer"}
        if self.id_token_claims is not None:
            payload["id_token"] = jwt.encode({"alg": "RS256", "kid": "k1"}, self.id_token_claims, self.signing_key)
        return httpx2.Response(200, json=payload)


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


def test_google_login_start_redirects_to_google_with_http_only_state_cookie(login_client):
    response = login_client.get("/auth/google")

    location = urlparse(response.headers["location"])
    query = parse_qs(location.query)
    assert location.netloc == "accounts.google.com"
    assert query["redirect_uri"] == ["https://app.example/auth/google/callback"]
    assert query["scope"] == ["openid email"]
    assert query["prompt"] == ["select_account"]
    cookie = response.headers["set-cookie"].lower()
    assert cookie.startswith("google_oauth_state=")
    assert "path=/auth/google;" in cookie
    assert "httponly" in cookie
    assert "samesite=lax" in cookie
    assert "secure" in cookie


def test_server_application_google_login_start_redirects_with_state_cookie(client, login_settings, fake_google):
    """state 쿠키 미들웨어는 server.py 가 붙인다 — 빠지면 로그인 시작이 500 이 된다."""
    response = client.get("/auth/google", follow_redirects=False)

    assert response.status_code == 302
    assert response.headers["set-cookie"].startswith("google_oauth_state=")


@pytest.mark.parametrize(
    "failure",
    [httpx2.Response(503), httpx2.Response(200, text="<html></html>")],
    ids=["unavailable", "not_json"],
)
def test_google_login_start_discovery_failure_returns_502(login_client, fake_google, failure):
    fake_google.failures[_DISCOVERY_PATH] = failure

    assert login_client.get("/auth/google").status_code == 502


def test_google_callback_cloud_run_http_application_url_returns_503(login_client, monkeypatch):
    """APPLICATION_URL 은 콜백 주소와 쿠키 Secure 판정의 기준이다 — Cloud Run 에서 https 가 아니면 콜백을 막는다."""
    monkeypatch.setenv("K_SERVICE", "algo-review")
    monkeypatch.setattr(login_gate.settings, "application_url", "http://localhost:8080")

    assert login_client.get("/auth/google/callback").status_code == 503


@pytest.mark.parametrize("state", ["s2", "상태"], ids=["mismatch", "non_ascii"])
def test_google_callback_invalid_state_returns_400_without_session(login_client, fake_google, state):
    _start_login(login_client)

    response = _finish_login(login_client, state)

    assert response.status_code == 400
    assert SESSION_COOKIE not in response.cookies
    assert fake_google.token_requests == []


def test_google_callback_without_state_cookie_returns_400(login_client, fake_google):
    """다른 브라우저에서 시작한 로그인의 콜백 주소를 열어도 로그인되지 않는다."""
    state = _start_login(login_client)["state"]
    login_client.cookies.clear()

    assert _finish_login(login_client, state).status_code == 400
    assert fake_google.token_requests == []


@pytest.mark.parametrize("params", [{"error": "access_denied", "code": "c"}, {}], ids=["denied", "missing_code"])
def test_google_callback_denied_or_missing_code_returns_400(login_client, fake_google, params):
    state = _start_login(login_client)["state"]

    response = login_client.get("/auth/google/callback", params={"state": state, **params})

    assert response.status_code == 400
    assert fake_google.token_requests == []


def test_google_callback_token_request_timeout_returns_502(login_client, fake_google):
    state = _start_login(login_client)["state"]
    fake_google.failures["/token"] = httpx2.ReadTimeout("시간 초과")

    response = _finish_login(login_client, state)

    assert response.status_code == 502
    assert SESSION_COOKIE not in response.cookies


def test_google_callback_allowed_verified_email_sets_secure_session_cookie(login_client, fake_google):
    query = _start_login(login_client)
    fake_google.id_token_claims = _build_claims(query["nonce"], email="You@Gmail.com")

    response = _finish_login(login_client, query["state"])

    assert response.status_code == 307
    assert response.headers["location"] == "/"
    assert fake_google.token_requests[0]["code"] == "c"
    assert fake_google.token_requests[0]["redirect_uri"] == "https://app.example/auth/google/callback"
    session = response.cookies.get(SESSION_COOKIE)
    assert get_session_email(session) == _EMAIL
    session_cookie = response.headers.get_list("set-cookie")[0]
    assert session_cookie.startswith(f"{SESSION_COOKIE}={session};")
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


@pytest.mark.parametrize(
    "overrides",
    [{"aud": "other"}, {"iss": "https://evil.example"}, {"exp": 1}, {"nonce": "replayed"}],
    ids=["aud", "iss", "exp", "nonce"],
)
def test_google_callback_foreign_or_expired_id_token_returns_502(login_client, fake_google, overrides):
    query = _start_login(login_client)
    fake_google.id_token_claims = _build_claims(query["nonce"], **overrides)

    response = _finish_login(login_client, query["state"])

    assert response.status_code == 502
    assert SESSION_COOKIE not in response.cookies


def test_google_callback_id_token_signed_by_foreign_key_returns_502(login_client, fake_google):
    query = _start_login(login_client)
    fake_google.id_token_claims = _build_claims(query["nonce"])
    fake_google.signing_key = _FOREIGN_KEY

    response = _finish_login(login_client, query["state"])

    assert response.status_code == 502
    assert SESSION_COOKIE not in response.cookies


def test_google_callback_response_without_id_token_returns_502(login_client):
    query = _start_login(login_client)

    assert _finish_login(login_client, query["state"]).status_code == 502
