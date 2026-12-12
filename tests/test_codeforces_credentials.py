"""Codeforces 자격증명이 예외 메시지로 새어 나가지 않는지.

서명 호출은 apiKey·apiSig 를 쿼리스트링에 넣고, requests 계열 예외 메시지는 요청 URL 전문을
포함한다(urllib3 MaxRetryError 를 감싸며 "Max retries exceeded with url: ...&apiKey=..." 를 남긴다).
그 원문이 라우터 detail 로 나가면 운영자 키와 유효 서명이 요청자에게 돌아간다.
"""

import pytest
import requests

from clients import codeforces
from routes import import_codeforces

_KEY = "SECRETKEY123"
_SIG_SECRET = "SIGSECRET456"


def _connection_error_with_url(*args, **kwargs):
    # requests 가 실제로 만드는 메시지 형태를 흉내낸다 — URL 전문이 들어간다.
    params = kwargs.get("params", {})
    raise requests.ConnectionError(
        "HTTPSConnectionPool(host='codeforces.com', port=443): Max retries exceeded with url: "
        f"/api/user.status?apiKey={params.get('apiKey')}&apiSig={params.get('apiSig')}"
    )


def test_get_codeforces_user_submissions_transport_error_message_omits_credentials(monkeypatch):
    monkeypatch.setattr(codeforces.requests, "get", _connection_error_with_url)

    with pytest.raises(ValueError) as caught:
        codeforces.get_codeforces_user_submissions("x", api_key=_KEY, api_secret=_SIG_SECRET)

    assert _KEY not in str(caught.value)
    assert "apiSig" not in str(caught.value)


def test_import_codeforces_unexpected_error_detail_omits_exception_text(minimal_app, monkeypatch):
    """클라이언트가 치환하지 못한 예외도 라우터 detail 에 원문을 싣지 않는다(2중 방어)."""

    def _unexpected_error(*args, **kwargs):
        raise RuntimeError(f"apiKey={_KEY} leaked through an unexpected path")

    monkeypatch.setattr(codeforces.requests, "get", _unexpected_error)
    client = minimal_app(import_codeforces.router, raise_server_exceptions=False)

    r = client.post("/api/import-codeforces", json={"handle": "tourist"})

    assert r.status_code == 502
    assert _KEY not in r.text
