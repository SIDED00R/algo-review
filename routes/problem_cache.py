"""문제 뷰어 응답의 캐시(프로세스 메모리 + DB) + 같은 키의 동시 요청 병합.

`/api/problem/{codeforces,leetcode,boj}/…` 가 쓴다. 캐시 키는 라우터가 플랫폼 접두사를 붙여 만든다
(`codeforces:4A`·`leetcode:two-sum`·`boj:1000`).
"""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable

import anyio
from sqlalchemy.exc import SQLAlchemyError

import db
from llm.statement_translator import TRUNCATION_NOTICE

logger = logging.getLogger("uvicorn.error")

_MAX_CACHED_PROBLEM_COUNT = 200
# 번역에 실패한 응답을 메모리에 두는 시간. 지나면 다시 수집해 번역한다.
_FALLBACK_TTL_SECONDS = 60

# 저장된 응답은 만들 때의 코드 그대로다 — 응답 필드, 본문 파싱, 번역 방식을 바꾸면 v 번호를 올려 옛 저장본을 버린다.
_STORED_KEY_PREFIX = "viewer:v1:"
_STORED_TTL_SECONDS = 90 * 24 * 60 * 60  # 원래 사이트가 본문·예제를 고치면 이 안에 반영된다
_STORE_TIMEOUT_SECONDS = 3


class ProblemCache:
    """응답은 메모리에 두고, 번역까지 끝난 것은 DB(`api_cache`)에도 남긴다.

    메모리 쪽은 인스턴스 로컬이다 — 다른 인스턴스로 라우팅된 요청은 DB 저장본이 없으면 각자 수집한다.
    """

    def __init__(self) -> None:
        # key → (응답, 만료 시각). 만료 시각이 None 이면 만료되지 않는다.
        self._entries: dict[str, tuple[dict, float | None]] = {}
        # key → 진행 중인 수집·번역 작업. 캐시에 들어가기 전 구간(스크래핑 + 유료 번역)이 수 초~십수 초라
        # 그 사이의 같은 요청은 새로 수집하지 않고 이 작업의 결과를 기다린다.
        self._tasks: dict[str, asyncio.Task] = {}

    def get_cached(self, key: str) -> dict | None:
        """메모리에 있는 응답. DB 는 보지 않는다."""
        entry = self._entries.get(key)
        if entry is None:
            return None
        result, expires_at = entry
        if expires_at is not None and time.time() > expires_at:
            del self._entries[key]
            return None
        return result

    async def save_result(self, key: str, result: dict, translation_ok: bool) -> None:
        """응답을 캐시에 넣는다. 번역에 실패한 응답은 메모리에만 잠시 둔다."""
        self._set_cached(key, result, translation_ok)
        # 잘린 번역은 DB 에 남기지 않는다 — 남기면 온전한 번역을 받을 수 있게 된 뒤에도 잘린 본문이 계속 나온다.
        if translation_ok and TRUNCATION_NOTICE not in json.dumps(result, ensure_ascii=False):
            await _call_store(db.set_cache, _STORED_KEY_PREFIX + key, result)

    async def run_deduplicated(self, key: str, factory: Callable[[], Awaitable[dict]]) -> dict:
        """캐시(메모리 → DB)에 있으면 그 값을, 없으면 factory() 작업을 한 번만 띄워 그 결과를 돌려준다.

        결과의 캐시 저장은 factory 가 save_result 로 직접 한다 — 번역 성공 여부를 아는 쪽이다.
        """
        cached = self.get_cached(key)
        if cached is not None:
            return cached

        task = self._tasks.get(key)
        if task is None:
            # 이벤트 루프 단일 스레드라 조회~등록 사이에 다른 요청이 끼어들지 않는다.
            task = asyncio.ensure_future(self._load_stored_or_build(key, factory))
            self._tasks[key] = task
            task.add_done_callback(lambda finished: self._release_task(key, finished))
        # shield 로 대기자를 개시자의 취소에서 떼어낸다 — 개시 요청이 끊겨도 작업과 다른 대기자는 계속된다.
        return await asyncio.shield(task)

    def clear(self) -> None:
        """메모리 캐시와 진행 중 작업을 비운다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
        self._entries.clear()
        self._tasks.clear()

    def _set_cached(self, key: str, result: dict, translation_ok: bool) -> None:
        # 이미 있는 키를 갱신할 때는 항목 수가 늘지 않는다 — 그때도 축출하면
        # 번역을 재시도할 때마다 무관한 문제 하나가 캐시에서 밀려난다.
        if key not in self._entries and len(self._entries) >= _MAX_CACHED_PROBLEM_COUNT:
            self._entries.pop(next(iter(self._entries)))
        self._entries[key] = (result, None if translation_ok else time.time() + _FALLBACK_TTL_SECONDS)

    async def _load_stored_or_build(self, key: str, factory: Callable[[], Awaitable[dict]]) -> dict:
        stored = await _call_store(db.get_cache, _STORED_KEY_PREFIX + key, _STORED_TTL_SECONDS)
        if stored is None:
            return await factory()
        self._set_cached(key, stored, True)
        return stored

    def _release_task(self, key: str, task: asyncio.Task) -> None:
        """끝난 작업을 맵에서 지운다 — 실패·취소도 지운다(다음 요청이 다시 수집한다)."""
        self._tasks.pop(key, None)
        if not task.cancelled():
            task.exception()  # 대기자가 모두 끊긴 경우의 "never retrieved" 경고를 막는다


async def _call_store(function: Callable, *args):
    """DB 저장본을 읽거나 쓴다. DB 가 멈춰 있어도 문제는 열려야 하므로 실패는 로그만 남기고 None.

    asyncio.to_thread 를 쓰지 않는다 — 수집·번역과 같은 스레드풀이라, 번역이 풀을 채우면 조회가 줄을 서다
    시간을 넘기고, DB 가 매달리면 버려진 스레드가 풀을 채워 다른 문제까지 열리지 않는다."""
    try:
        with anyio.fail_after(_STORE_TIMEOUT_SECONDS):
            return await anyio.to_thread.run_sync(function, *args, abandon_on_cancel=True)
    except (SQLAlchemyError, TimeoutError) as e:
        logger.warning("문제 본문 저장본을 읽거나 쓰지 못했다(%s): %s", args[0], type(e).__name__)
        return None


# 뷰어 라우터들과 예제 라우터가 함께 쓰는 캐시.
viewer_cache = ProblemCache()
