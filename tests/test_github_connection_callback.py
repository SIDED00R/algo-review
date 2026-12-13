"""GitHub OAuth 콜백은 실패해도 500 이 아니라 리다이렉트여야 한다.

compare_digest 는 non-ASCII str 에 TypeError 를 던진다 — state 쿼리와 oauth_nonce 쿠키는
요청자가 정하는 임의 문자열이라 그대로 넣으면 500 이 샌다. 이 경로의 정상 실패는 리다이렉트다.
"""

import pytest

from routes import github_connection


@pytest.fixture
def minimal_client(minimal_application):
    return minimal_application(github_connection.router)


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
