"""CF 제출 목록(user.status)에서 코드를 읽는다."""

import base64

from clients import codeforces

_SUBMISSION = {
    "verdict": "OK",
    "problem": {"contestId": 4, "index": "A", "name": "Watermelon", "rating": 800, "tags": ["math"]},
    "programmingLanguage": "PyPy 3-64",
    "creationTimeSeconds": 1_700_000_000,
}
_SOURCE_BASE64 = base64.b64encode("n = int(input())\r\nprint(n)  # 출력\r\n".encode()).decode()


class _SubmissionsResponse:
    """CF 처럼 `includeSources=true` 로 요청했을 때만 코드를 싣는다."""

    status_code = 200
    ok = True

    def __init__(self, parameters):
        self._includes_source = parameters.get("includeSources") == "true"

    def json(self):
        source = {"sourceBase64": _SOURCE_BASE64} if self._includes_source else {}
        return {"status": "OK", "result": [{**_SUBMISSION, **source}]}

    def raise_for_status(self):
        pass


def _fake_get(url, params=None, headers=None, timeout=None):
    return _SubmissionsResponse(params)


def test_get_codeforces_user_submissions_with_key_source_decoded_with_lf_line_endings(monkeypatch):
    """CF 는 코드를 `sourceBase64` 에 CRLF 줄바꿈으로 준다. 다른 필드를 읽으면 오류 없이 코드가 빈다."""
    monkeypatch.setattr(codeforces.requests, "get", _fake_get)

    submissions = codeforces.get_codeforces_user_submissions("x", api_key="key", api_secret="secret")

    assert submissions[0]["code"] == "n = int(input())\nprint(n)  # 출력\n"


def test_get_codeforces_user_submissions_without_key_code_empty(monkeypatch):
    monkeypatch.setattr(codeforces.requests, "get", _fake_get)

    assert codeforces.get_codeforces_user_submissions("x")[0]["code"] == ""
