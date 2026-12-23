"""요청자별 분당 상한과 전체 분당 상한.

프로세스 로컬이라 인스턴스가 둘 이상이면 상한도 인스턴스별로만 성립한다.
"""

import threading
import time

from fastapi import HTTPException


class RateLimiter:
    """최근 60초 호출을 요청자 키별로 센다.

    키별 상한과 키에 관계없는 전체 상한을 함께 건다. 기록한 키 수가 상한을 넘으면 가장 오래 조용한 키부터
    버려, 키가 끝없이 바뀌어도 기록이 자라지 않는다.
    """

    def __init__(self, per_client_limit: int, total_limit: int, max_clients: int, message: str) -> None:
        self._per_client_limit = per_client_limit
        self._total_limit = total_limit
        self._max_clients = max_clients
        self._message = message
        self._lock = threading.Lock()
        self._calls_by_client: dict[str, list[float]] = {}
        self._calls: list[float] = []

    def enforce(self, client: str) -> None:
        """상한 안이면 호출을 기록하고, 넘으면 기록하지 않고 429 를 낸다."""
        if not self._try_acquire(client, time.time()):
            raise HTTPException(status_code=429, detail=self._message)

    def clear(self) -> None:
        """기록을 모두 비운다."""
        with self._lock:
            self._calls_by_client.clear()
            self._calls.clear()

    def _try_acquire(self, client: str, now: float) -> bool:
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
