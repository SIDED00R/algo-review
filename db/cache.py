"""외부 API 파생 페이로드의 DB 캐시 — Cloud Run 콜드 스타트에도 살아남는다.

TTL은 컬럼이 아니라 읽기 시점에 판정한다.
"""

import json
import logging
from datetime import UTC, datetime

from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import ApiCache

logger = logging.getLogger("uvicorn.error")


def _fetch(key: str):
    with open_session() as session:
        entry = session.get(ApiCache, key)
        if entry is None:
            return None
        return entry.payload, entry.updated_at


def get_cache(key: str, max_age_seconds: int) -> dict | list | None:
    """신선한 캐시 페이로드를 반환한다. 부재·만료 시 None."""
    row = _fetch(key)
    if not row:
        return None
    payload, updated_at = row
    # updated_at 은 오프셋 붙은 ISO 다. 파싱 불가한 값은 만료로 본다.
    try:
        age_seconds = (datetime.now(UTC) - datetime.fromisoformat(updated_at)).total_seconds()
    except (TypeError, ValueError):
        return None
    if age_seconds > max_age_seconds:
        return None
    # 손상된 페이로드(수동 편집, 부분 쓰기 등)도 감싼다. 파싱 실패는 만료로 본다.
    try:
        return json.loads(payload)
    except (TypeError, ValueError):
        return None


def get_stale_cache(key: str) -> dict | list | None:
    """수명과 무관하게 캐시 페이로드를 반환한다 — 외부 API 실패 시 폴백용."""
    row = _fetch(key)
    if not row:
        return None
    try:
        return json.loads(row[0])
    except (TypeError, ValueError):
        # 손상된 페이로드는 없는 것으로 본다.
        return None


def set_cache(key: str, payload: dict | list) -> None:
    """JSON 직렬화 가능한 페이로드를 upsert한다.

    merge() 는 SELECT 후 없으면 INSERT 라, 인스턴스 두 개가 같은 키를 동시에 채우면
    한쪽이 IntegrityError 를 받는다. 캐시 쓰기는 부수 효과다.
    """
    data = json.dumps(payload, ensure_ascii=False)
    now = datetime.now(UTC).isoformat()
    try:
        with open_session(commit=True) as session:
            session.merge(ApiCache(cache_key=key, payload=data, updated_at=now))
    except IntegrityError:
        logger.info("캐시 동시 쓰기 충돌 — 다른 인스턴스가 먼저 채웠다 (key=%s)", key)
