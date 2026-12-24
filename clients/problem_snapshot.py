"""프로세스에 하나 두는 문제 목록. 처음 쓸 때 받고, 목록에 없는 문제를 만나면 다시 받는다."""

import logging
import threading
import time
from collections.abc import Callable

logger = logging.getLogger("uvicorn.error")

# 목록 전체는 수 MB 다. 오타 반복이 매번 전체 재다운로드로 번지지 않게 한다.
_REFRESH_COOLDOWN_SECONDS = 600


class ProblemSnapshot[Problems]:
    """처음 쓸 때 한 번 받아 여러 스레드가 나눠 쓰는 문제 목록. 다시 받는 데 실패하면 받아 둔 목록을 그대로 쓴다."""

    def __init__(self, platform_name: str, load: Callable[[], Problems], fetch: Callable[[], Problems]) -> None:
        """목록을 받는 함수 둘을 정한다. load 는 첫 조회에, fetch 는 다시 받을 때 부른다.

        둘 다 목록을 얻지 못하면 예외를 던진다.
        """
        self._platform_name = platform_name
        self._load = load
        self._fetch = fetch
        self._lock = threading.Lock()
        self._value: Problems | None = None
        self._refreshed_at = 0.0

    def get(self) -> Problems:
        """받은 적이 없으면 받아 돌려준다. 받은 뒤에는 잠그지 않는다."""
        value = self._value
        if value is not None:
            return value
        with self._lock:
            # 기다리는 동안 다른 스레드가 이미 채웠으면 그대로 쓴다.
            if self._value is None:
                self._value = self._load()
            return self._value

    def try_refresh(self) -> bool:
        """새로 받는 데 성공했을 때만 바꾸고 True. 쿨다운 안이거나 다른 스레드가 받는 중이면 False."""
        if not self._lock.acquire(blocking=False):
            return False
        try:
            now = time.time()
            if now - self._refreshed_at < _REFRESH_COOLDOWN_SECONDS:
                return False
            self._refreshed_at = now
            self._value = self._fetch()
        except (ValueError, AttributeError, TypeError) as e:
            logger.warning("%s 문제 목록 갱신 실패 — 기존 목록을 유지한다: %s", self._platform_name, e)
            return False
        finally:
            self._lock.release()
        return True

    def clear(self) -> None:
        """목록과 쿨다운을 기동 직후로 되돌린다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
        with self._lock:
            self._value = None
            self._refreshed_at = 0.0
