"""Alembic 마이그레이션 — 빈 DB 가 upgrade head 로 수렴하는지 확인한다."""

# conftest 를 `tests.conftest` 로 임포트하면 pytest 가 이미 top-level `conftest` 로
# 올려 둔 것과 **다른 모듈 객체**가 생긴다(Settings() 재평가 포함). 지금은 두 값이
# 결정적이라 무해하지만, conftest 에 가변 상태가 생기면 두 사본이 갈린다.
from conftest import TABLES
from sqlalchemy import inspect

from db.connection import get_engine

# conftest 와 같은 목록을 쓴다 — 두 곳에 적으면 테이블 추가 시 한쪽만 고쳐져
# truncate 누락으로 조용한 테스트 오염이 생긴다.
_EXPECTED_TABLES = set(TABLES)


def _get_table_names():
    return set(inspect(get_engine()).get_table_names())


def test_run_migrations_fresh_db_creates_every_model_table():
    # fresh_db 픽스처가 이미 run_migrations 를 돌렸다. 부분집합이 아니라 등가로 본다 —
    # 부분집합이면 새 모델을 추가하고 마이그레이션을 빠뜨려도 통과한다.
    assert _get_table_names() - {"alembic_version"} == _EXPECTED_TABLES
    assert "alembic_version" in _get_table_names()
