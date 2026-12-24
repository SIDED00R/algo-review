"""/api/leetcode/submit — 소유자 세션 쿠키가 응답에 새지 않는 것."""

from requests.cookies import RequestsCookieJar

from clients import leetcode, leetcode_judge
from routes import leetcode_judge as route


class _Response:
    status_code = 200

    def __init__(self, payload):
        self._payload = payload

    def json(self):
        return self._payload


class _LeakySession:
    """채점기 호출이 예상 밖 예외를 낸다. 예외 문구에 세션 쿠키 값이 실린 경우다."""

    def __init__(self):
        self.cookies = RequestsCookieJar()
        self.headers = {}

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return None

    def post(self, url, data=None, timeout=None):
        raise RuntimeError("LEETCODE_SESSION=owner-session")


def test_api_leetcode_submit_unexpected_error_hides_exception_text(minimal_application, monkeypatch):
    question = {"questionId": "1", "questionFrontendId": "1", "title": "Two Sum", "titleSlug": "two-sum"}
    monkeypatch.setattr(leetcode.requests, "post", lambda *args, **kwargs: _Response({"data": {"question": question}}))
    monkeypatch.setattr(leetcode_judge.requests, "Session", _LeakySession)
    monkeypatch.setattr(leetcode_judge.settings, "leetcode_session", "owner-session")
    monkeypatch.setattr(leetcode_judge.settings, "leetcode_csrf_token", "owner-csrf")

    response = minimal_application(route.router).post(
        "/api/leetcode/submit", json={"problem_reference": "two-sum", "code": "x"}
    )

    assert response.status_code == 502
    assert "owner-session" not in response.text
