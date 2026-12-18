"""요청자 키 수 상한. 운영 설정(전체 120회, 키 4096개)으로는 닿지 않아 작은 상한으로 확인한다."""

from routes.rate_limit import ClientRateLimit


def test_client_rate_limit_clients_over_cap_forget_oldest_client_only():
    """키는 요청자가 정한다(X-Forwarded-For) — 키 수 상한을 넘으면 가장 오래 조용한 키의 기록만 버린다."""
    limit = ClientRateLimit(per_client_limit=1, total_limit=100, max_clients=2)
    limit.try_acquire("a", now=1000.0)
    limit.try_acquire("b", now=1001.0)
    limit.try_acquire("c", now=1002.0)

    assert limit.try_acquire("a", now=1003.0) is True
    assert limit.try_acquire("c", now=1003.0) is False
