"""CF 제출 목록(user.status)에서 코드를 읽는다."""

import base64

from clients import codeforces

_SUBMISSION = {
    "verdict": "OK",
    "problem": {"contestId": 4, "index": "A", "name": "Watermelon", "rating": 800, "tags": ["math"]},
    "programmingLanguage": "PyPy 3-64",
    "creationTimeSeconds": 1_700_000_000,
}


def _stub_submissions(monkeypatch, submission):
    monkeypatch.setattr(codeforces, "_request_codeforces_api", lambda *arguments, **options: [submission])


def test_get_codeforces_user_submissions_base64_source_decoded_with_lf_line_endings(monkeypatch):
    """CF 는 코드를 `sourceBase64` 에 CRLF 줄바꿈으로 준다. 다른 필드를 읽으면 오류 없이 코드가 빈다."""
    encoded = base64.b64encode("n = int(input())\r\nprint(n)  # 출력\r\n".encode()).decode()
    _stub_submissions(monkeypatch, {**_SUBMISSION, "sourceBase64": encoded})

    submissions = codeforces.get_codeforces_user_submissions("x", api_key="key", api_secret="secret")

    assert submissions[0]["code"] == "n = int(input())\nprint(n)  # 출력\n"


def test_get_codeforces_user_submissions_without_key_code_empty(monkeypatch):
    _stub_submissions(monkeypatch, _SUBMISSION)

    assert codeforces.get_codeforces_user_submissions("x")[0]["code"] == ""
