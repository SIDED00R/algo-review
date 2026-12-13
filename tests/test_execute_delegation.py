"""/api/execute 의 위임 인증, 오류 응답의 비노출, 요청 상한(ARCHITECTURE.md 보안 경계 1·13번).

앱은 코드를 직접 실행하지 않고 실행 서비스로 넘긴다. 실행 서비스는 앱 SA 의 ID 토큰만 받는다.
"""

import pytest
import requests

from routes import execute as execute_route

_URL = "https://executor.example.run.app"
_REQUEST = {"code": "print(1)", "language": "Python 3", "stdin": "", "timeout_seconds": 5}
_RUN_RESULT = {"stdout": "1\n", "stderr": "", "exit_code": 0, "elapsed_milliseconds": 12}


class _Response:
    def __init__(self, status_code, payload=None, text=""):
        self.status_code = status_code
        self._payload = payload
        self.text = text

    def json(self):
        return self._payload

    def raise_for_status(self):
        pass


def _serve_metadata_token(url, params=None, headers=None, timeout=None):
    """메타데이터 서버 대역. audience 를 담은 토큰을 준다."""
    return _Response(200, text=f"tok:{params['audience']}")


@pytest.fixture
def client(minimal_application):
    return minimal_application(execute_route.router)


@pytest.fixture
def executor_up(monkeypatch):
    """실행 서비스가 붙어 있고 실행 요청마다 성공을 돌려주는 상태."""
    monkeypatch.setattr(execute_route.settings, "executor_url", _URL)
    monkeypatch.setattr(execute_route.requests, "get", _serve_metadata_token)
    monkeypatch.setattr(execute_route.requests, "post", lambda *args, **kwargs: _Response(200, _RUN_RESULT))


def test_api_execute_with_executor_sends_identity_token_for_executor_audience(monkeypatch, executor_up, client):
    sent = []

    def fake_post(url, json=None, headers=None, timeout=None):
        sent.append((url, json, headers))
        return _Response(200, _RUN_RESULT)

    monkeypatch.setattr(execute_route.requests, "post", fake_post)

    response = client.post("/api/execute", json=_REQUEST)

    assert response.json() == _RUN_RESULT
    # audience 가 실행 서비스 URL 이 아니면 실행 서비스가 401 을 준다.
    assert sent == [(f"{_URL}/run", _REQUEST, {"Authorization": f"Bearer tok:{_URL}"})]


def test_api_execute_unreachable_executor_detail_omits_url_and_token(monkeypatch, executor_up, client):
    def fake_post(*args, **kwargs):
        raise requests.ConnectionError(f"failed to connect to {_URL} with Bearer tok")

    monkeypatch.setattr(execute_route.requests, "post", fake_post)

    response = client.post("/api/execute", json=_REQUEST)

    assert response.status_code == 502
    assert "Bearer" not in response.json()["detail"]
    assert _URL not in response.json()["detail"]


def _post_repeatedly(client, count: int, forwarded_for: str) -> None:
    for _ in range(count):
        client.post("/api/execute", json=_REQUEST, headers={"x-forwarded-for": forwarded_for})


def _post_from_distinct_clients(client, count: int) -> None:
    for i in range(count):
        client.post("/api/execute", json=_REQUEST, headers={"x-forwarded-for": f"5.5.5.{i}"})


def test_api_execute_31st_call_in_a_minute_returns_429_only_for_that_forwarded_client(executor_up, client):
    """분당 30회. Cloud Run 뒤에서는 request.client 가 GFE 라 X-Forwarded-For 첫 항목으로 센다."""
    _post_repeatedly(client, 30, "203.0.113.7, 130.211.0.1")

    noisy = client.post("/api/execute", json=_REQUEST, headers={"x-forwarded-for": "203.0.113.7, 130.211.0.1"})
    other = client.post("/api/execute", json=_REQUEST, headers={"x-forwarded-for": "198.51.100.4"})

    assert noisy.status_code == 429
    assert other.status_code == 200


def test_api_execute_121st_call_in_a_minute_returns_429_even_from_new_forwarded_client(executor_up, client):
    """X-Forwarded-For 는 요청자가 정할 수 있다 — 매번 새 값을 보내도 전역 분당 120회에 걸린다."""
    _post_from_distinct_clients(client, 120)

    response = client.post("/api/execute", json=_REQUEST, headers={"x-forwarded-for": "198.51.100.4"})

    assert response.status_code == 429


def test_enforce_rate_limit_forged_keys_beyond_bucket_cap_keep_bucket_count_capped(monkeypatch):
    """요청자가 정하는 키(XFF)로 무한히 자라지 않는다 — 상한을 넘으면 가장 오래된 것부터 버려진다.

    전역 한도를 끈 상태에서만 이 분기에 닿는다.
    """
    monkeypatch.setattr(execute_route, "_recent_calls", {})
    monkeypatch.setattr(execute_route, "_global_calls", [])
    # 이 테스트는 버킷 수 상한만 본다 — 전역 상한은 다른 테스트가 이미 검증했다.
    monkeypatch.setattr(execute_route, "_GLOBAL_LIMIT", 10**9)

    for i in range(execute_route._MAX_BUCKETS + 500):
        execute_route._enforce_rate_limit(f"forged-{i}")

    assert len(execute_route._recent_calls) <= execute_route._MAX_BUCKETS
