"""서명한 요청의 apiKey·apiSig 가 예외 메시지와 응답에 실리지 않는지."""

from urllib.parse import urlencode

import pytest
import requests

from clients import codeforces
from routes import import_codeforces

_KEY = "SECRETKEY123"
_SIGNATURE_SECRET = "SIGSECRET456"


def _raise_connection_error_with_url(*args, **kwargs):
    # requests 가 실제로 만드는 메시지 형태를 흉내낸다 — URL 전문이 들어간다.
    parameters = kwargs.get("params", {})
    raise requests.ConnectionError(
        "HTTPSConnectionPool(host='codeforces.com', port=443): Max retries exceeded with url: "
        f"/api/user.status?apiKey={parameters.get('apiKey')}&apiSig={parameters.get('apiSig')}"
    )


def test_get_codeforces_user_submissions_transport_error_message_omits_credentials(monkeypatch):
    monkeypatch.setattr(codeforces.requests, "get", _raise_connection_error_with_url)

    with pytest.raises(ValueError) as caught:
        codeforces.get_codeforces_user_submissions("x", api_key=_KEY, api_secret=_SIGNATURE_SECRET)

    assert _KEY not in str(caught.value)
    assert "apiSig" not in str(caught.value)


class _SignedErrorResponse:
    """오류 응답. raise_for_status 를 부르면 실제 requests 처럼 서명된 요청 URL 이 메시지에 들어간다."""

    def __init__(self, status, payload, parameters):
        self.status_code = status
        self.ok = False
        self._payload = payload
        self._parameters = parameters

    def json(self):
        if self._payload is None:
            raise ValueError("not json")
        return self._payload

    def raise_for_status(self):
        raise requests.HTTPError(f"{self.status_code} Error for url: .../user.status?{urlencode(self._parameters)}")


def _fake_get(status, payload):
    def get(url, params=None, headers=None, timeout=None):
        return _SignedErrorResponse(status, payload, params)

    return get


def test_get_codeforces_user_submissions_comment_error_hides_api_credentials(monkeypatch):
    monkeypatch.setattr(
        codeforces.requests,
        "get",
        _fake_get(400, {"status": "FAILED", "comment": "handle: User with handle x not found"}),
    )

    with pytest.raises(ValueError) as caught:
        codeforces.get_codeforces_user_submissions("x", api_key=_KEY, api_secret=_SIGNATURE_SECRET)

    assert _KEY not in str(caught.value)
    assert "apiSig" not in str(caught.value)


def test_get_codeforces_user_submissions_server_error_hides_api_credentials(monkeypatch):
    """CF 가 HTML 오류 페이지를 준 경우."""
    monkeypatch.setattr(codeforces.requests, "get", _fake_get(502, None))

    with pytest.raises(ValueError) as caught:
        codeforces.get_codeforces_user_submissions("x", api_key=_KEY, api_secret=_SIGNATURE_SECRET)

    assert _KEY not in str(caught.value)
    assert "apiSig" not in str(caught.value)


def _raise_unexpected_error(*args, **kwargs):
    raise RuntimeError(f"apiKey={_KEY} leaked through an unexpected path")


def test_import_codeforces_unexpected_error_detail_omits_exception_text(minimal_application, monkeypatch):
    """클라이언트가 치환하지 못한 예외도 라우터 detail 에 원문을 싣지 않는다(2중 방어)."""
    monkeypatch.setattr(codeforces.requests, "get", _raise_unexpected_error)
    client = minimal_application(import_codeforces.router, raise_server_exceptions=False)

    response = client.post("/api/import-codeforces", json={"handle": "tourist"})

    assert response.status_code == 502
    assert _KEY not in response.text
