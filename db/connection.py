"""SQLAlchemy 엔진·세션 관리.

- 엔진은 지연(lazy) 싱글턴이다 — import 시점에 연결하지 않으므로 온디맨드 DB 가 정지 상태여도
  앱 기동을 막지 않는다.
- pool_pre_ping 으로 Cloud SQL 온디맨드 재시작 후의 stale 커넥션을 자동 복구한다.
"""

import json
import math
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache

from sqlalchemy import Engine, create_engine, event, make_url
from sqlalchemy.orm import Session

from config import Settings

# cache 는 동시에 온 첫 호출을 합치지 않는다. 기동 직후 HTTP 요청 여러 개가 겹치면 엔진이 두 개 생기고
# 한쪽 풀이 dispose 없이 누수된다.
_engine_lock = threading.Lock()


def get_engine() -> Engine:
    with _engine_lock:
        return _create_engine()


@cache
def _create_engine() -> Engine:
    url = Settings().sqlalchemy_url  # 매 생성마다 환경변수를 새로 읽는다(테스트에서 URL 교체 가능).
    # 예외 문자열에 바인딩 값을 싣지 않는다 — GitHub 토큰과 LeetCode 세션 쿠키가 바인딩 값으로 저장된다.
    kwargs = {"pool_pre_ping": True, "hide_parameters": True}
    if make_url(url).get_backend_name() == "sqlite":
        # FastAPI 동기 라우트는 스레드풀에서 돌고 커넥션이 스레드를 넘나든다.
        kwargs["connect_args"] = {"check_same_thread": False}
        engine = create_engine(url, **kwargs)
        event.listen(engine, "connect", _add_cosine_distance)
        return engine
    return create_engine(url, **kwargs)


def _add_cosine_distance(connection, _record) -> None:
    """운영 PostgreSQL 의 pgvector 가 주는 cosine_distance 를 SQLite 에도 만든다."""
    connection.create_function("cosine_distance", 2, _compute_cosine_distance, deterministic=True)


def _compute_cosine_distance(left: str, right: str) -> float:
    left_values, right_values = json.loads(left), json.loads(right)
    return 1 - math.sumprod(left_values, right_values) / (math.hypot(*left_values) * math.hypot(*right_values))


def dispose_engine() -> None:
    """엔진 싱글턴을 폐기한다 — 테스트에서 DB URL 을 바꿀 때 사용."""
    with _engine_lock:
        if _create_engine.cache_info().currsize:
            _create_engine().dispose()
            _create_engine.cache_clear()


@contextmanager
def open_session(commit: bool = False) -> Iterator[Session]:
    """세션 수명을 관리한다. commit=True 면 정상 종료 시 커밋한다."""
    with Session(get_engine(), expire_on_commit=False) as session:
        yield session
        if commit:
            session.commit()
