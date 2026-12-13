"""/api/leetcode/run · /api/leetcode/submit — 소유자 세션 쿠키가 응답에 새지 않는 것과 프로세스 전역 분당 상한."""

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


def _submit_repeatedly(client, count: int, body: dict) -> None:
    for _ in range(count):
        client.post("/api/leetcode/submit", json=body)


def test_api_leetcode_submit_21st_call_in_a_minute_returns_429(minimal_application, monkeypatch):
    # 앞선 테스트가 남긴 호출 기록을 1분 창 밖으로 밀어낸다. 이 테스트가 남기는 기록은 미래 시각이라
    # 이 뒤에 오는 /api/leetcode 호출은 429 가 된다.
    monkeypatch.setattr(route.time, "time", lambda: 10.0**10)
    client = minimal_application(route.router)
    # 채점기가 모르는 언어라 상한을 센 뒤 400 으로 끝난다 — LeetCode 를 부르지 않는다.
    body = {"problem_reference": "two-sum", "language": "java", "code": "x"}
    _submit_repeatedly(client, 20, body)

    assert client.post("/api/leetcode/submit", json=body).status_code == 429
