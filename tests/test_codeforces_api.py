"""서명된 CF API 요청의 오류가 자격증명을 흘리지 않는지.

서명된 요청의 쿼리스트링에는 apiKey·apiSig 가 들어 있고, requests 의 HTTPError 메시지는 요청 URL 전문을 포함한다.
그 예외가 새면 라우터의 `except Exception` 을 타고 응답 detail 과 로그에 운영자 키와 유효 서명이 남는다.
"""

from urllib.parse import urlencode

import pytest
import requests

from clients import codeforces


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
        codeforces.get_codeforces_user_submissions("x", api_key="SECRETKEY123", api_secret="SECRET456")

    assert "SECRETKEY123" not in str(caught.value)
    assert "apiSig" not in str(caught.value)


def test_get_codeforces_user_submissions_server_error_hides_api_credentials(monkeypatch):
    """CF 가 HTML 오류 페이지를 준 경우."""
    monkeypatch.setattr(codeforces.requests, "get", _fake_get(502, None))

    with pytest.raises(ValueError) as caught:
        codeforces.get_codeforces_user_submissions("x", api_key="SECRETKEY123", api_secret="SECRET456")

    assert "SECRETKEY123" not in str(caught.value)
    assert "apiSig" not in str(caught.value)
