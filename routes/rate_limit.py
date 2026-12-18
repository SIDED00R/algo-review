"""요청자별 분당 상한과 전체 분당 상한.

프로세스 로컬이라 인스턴스가 둘 이상이면 상한도 인스턴스별로만 성립한다.
"""

import threading


class ClientRateLimit:
    """최근 60초 호출을 요청자 키별로 센다.

    키(X-Forwarded-For 첫 항목)는 요청자가 정할 수 있다. 키별 상한은 프록시 뒤 사용자를 위한 몫이고,
    비용 상한은 키를 위조해도 넘지 못하는 전체 상한이 맡는다. 키 수 상한은 위조 키로 기록이 끝없이
    자라는 것을 막는다(가장 오래 조용한 키부터 버린다).
    """

    def __init__(self, per_client_limit: int, total_limit: int, max_clients: int) -> None:
        self._per_client_limit = per_client_limit
        self._total_limit = total_limit
        self._max_clients = max_clients
        self._lock = threading.Lock()
        self._calls_by_client: dict[str, list[float]] = {}
        self._calls: list[float] = []

    def try_acquire(self, client: str, now: float) -> bool:
        """상한 안이면 호출을 기록하고 True, 넘으면 기록하지 않고 False."""
        cutoff = now - 60
        with self._lock:
            # 조용해진 키는 지운다 — 지우지 않으면 요청한 키 수만큼 계속 자란다.
            for key in [key for key, hits in self._calls_by_client.items() if not hits or hits[-1] <= cutoff]:
                del self._calls_by_client[key]
            hits = [called_at for called_at in self._calls_by_client.get(client, []) if called_at > cutoff]
            if len(hits) >= self._per_client_limit:
                return False
            self._calls[:] = [called_at for called_at in self._calls if called_at > cutoff]
            if len(self._calls) >= self._total_limit:
                return False
            self._calls.append(now)
            hits.append(now)
            self._calls_by_client[client] = hits
            if len(self._calls_by_client) > self._max_clients:
                oldest_first = sorted(self._calls_by_client, key=lambda key: self._calls_by_client[key][-1])
                for key in oldest_first[: len(self._calls_by_client) - self._max_clients]:
                    del self._calls_by_client[key]
            return True

    def clear(self) -> None:
        """기록을 모두 비운다."""
        with self._lock:
            self._calls_by_client.clear()
            self._calls.clear()
