"""문제 뷰어 응답의 캐시(프로세스 메모리 + DB) + 같은 키의 동시 요청 병합.

`/api/problem/cf/{ref}`·`/api/problem/lc/{slug}`·`/api/problem/boj/{번호}` 가 쓴다. 캐시 키는 라우터가 플랫폼 접두사를
붙여 만든다(`cf:4A`·`lc:two-sum`·`boj:1000`). 번역까지 끝난 결과는 메모리에 만료 없이 두고 DB(`api_cache`)에도
남겨 인스턴스가 새로 떠도 다시 번역하지 않는다. 번역 실패 결과는 60초 뒤 재시도하도록 메모리에만 짧게 둔다.
"""

import asyncio
import json
import logging
import time
from collections.abc import Awaitable, Callable

import anyio
from sqlalchemy.exc import SQLAlchemyError

import db
from statement_translator import TRUNCATION_NOTICE

logger = logging.getLogger("uvicorn.error")

_CACHE_MAX = 200
# key → {"result": dict, "expires": float|None}
# expires=None: 영구 캐시(번역 성공), expires=timestamp: 단기 TTL(번역 실패 — 60초 후 재시도)
_CACHE: dict[str, dict] = {}
_FALLBACK_TTL_SECONDS = 60  # 번역 실패 시 재시도까지 대기 시간

# 저장된 응답은 만들 때의 코드 그대로다 — 응답 필드, 본문 파싱, 번역 방식을 바꾸면 v 번호를 올려 옛 저장본을 버린다.
_STORED_KEY_PREFIX = "viewer:v1:"
_STORED_TTL_SECONDS = 90 * 24 * 60 * 60  # 원래 사이트가 본문·예제를 고치면 이 안에 반영된다
_STORE_TIMEOUT_SECONDS = 3

# key → 진행 중인 수집·번역 작업. 캐시 미스가 겹치면 한 요청만 실제로 수집하고 나머지는
# 그 결과를 기다린다 — 캐시에 들어가기 전 구간(스크래핑 + 유료 번역)이 수 초~십수 초다.
# 인스턴스 로컬이다 — 다른 인스턴스로 라우팅된 요청은 각자 수집한다(메모리 캐시와 같은 한계).
_IN_FLIGHT: dict[str, asyncio.Task] = {}


def get_cached(key: str) -> dict | None:
    entry = _CACHE.get(key)
    if entry is None:
        return None
    expires = entry.get("expires")
    if expires is not None and time.time() > expires:
        del _CACHE[key]
        return None
    return entry["result"]


def _set_cached(key: str, result: dict, translation_ok: bool) -> None:
    # 이미 있는 키를 갱신할 때는 항목 수가 늘지 않는다 — 그때도 축출하면
    # 번역 재시도(60초 TTL 만료 후)마다 무관한 문제 하나가 캐시에서 밀려난다.
    if key not in _CACHE and len(_CACHE) >= _CACHE_MAX:
        _CACHE.pop(next(iter(_CACHE)))
    _CACHE[key] = {
        "result": result,
        "expires": None if translation_ok else time.time() + _FALLBACK_TTL_SECONDS,
    }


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


async def save_result(key: str, result: dict, translation_ok: bool) -> None:
    """응답을 캐시에 넣는다. translation_ok=False 면 60초 뒤 다시 번역한다."""
    _set_cached(key, result, translation_ok)
    # 잘린 번역은 DB 에 남기지 않는다 — 남기면 온전한 번역을 받을 수 있게 된 뒤에도 잘린 본문이 계속 나온다.
    if translation_ok and TRUNCATION_NOTICE not in json.dumps(result, ensure_ascii=False):
        await _call_store(db.set_cache, _STORED_KEY_PREFIX + key, result)


def reset_problem_cache() -> None:
    """메모리 캐시와 진행 중 작업을 비운다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
    _CACHE.clear()
    _IN_FLIGHT.clear()


def _release_in_flight(key: str, task: asyncio.Task) -> None:
    """끝난 작업을 맵에서 지운다 — 실패·취소도 지운다(다음 요청이 다시 수집한다)."""
    _IN_FLIGHT.pop(key, None)
    if not task.cancelled():
        task.exception()  # 대기자가 모두 끊긴 경우의 "never retrieved" 경고를 막는다


async def _load_stored_or_build(key: str, factory: Callable[[], Awaitable[dict]]) -> dict:
    stored = await _call_store(db.get_cache, _STORED_KEY_PREFIX + key, _STORED_TTL_SECONDS)
    if stored is None:
        return await factory()
    _set_cached(key, stored, True)
    return stored


async def run_deduplicated(key: str, factory: Callable[[], Awaitable[dict]]) -> dict:
    """캐시(메모리 → DB)에 있으면 그 값을, 없으면 factory() 작업을 한 번만 띄워 그 결과를 돌려준다.

    결과의 캐시 저장은 factory 가 save_result 로 직접 한다 — 번역 성공 여부를 아는 쪽이다.
    """
    cached = get_cached(key)
    if cached is not None:
        return cached

    task = _IN_FLIGHT.get(key)
    if task is None:
        # 이벤트 루프 단일 스레드라 조회~등록 사이에 다른 요청이 끼어들지 않는다.
        task = asyncio.ensure_future(_load_stored_or_build(key, factory))
        _IN_FLIGHT[key] = task
        task.add_done_callback(lambda finished, task_key=key: _release_in_flight(task_key, finished))
    # shield 로 대기자를 개시자의 취소에서 떼어낸다 — 개시 요청이 끊겨도 작업과 다른 대기자는 계속된다.
    return await asyncio.shield(task)
