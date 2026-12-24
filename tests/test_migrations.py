"""Alembic 마이그레이션 — 빈 DB 가 upgrade head 로 수렴하는지 확인한다."""

# `tests.conftest` 로 임포트하면 pytest 가 올린 `conftest` 와 다른 모듈 객체가 생긴다.
from conftest import TABLES
from sqlalchemy import inspect

from db.connection import open_session

_EXPECTED_TABLES = set(TABLES)


def _get_table_names():
    with open_session() as session:
        return set(inspect(session.connection()).get_table_names())


def test_run_migrations_fresh_db_creates_every_model_table():
    # fresh_db 픽스처가 이미 run_migrations 를 돌렸다. 부분집합이 아니라 등가로 본다 —
    # 부분집합이면 새 모델을 추가하고 마이그레이션을 빠뜨려도 통과한다.
    assert _get_table_names() - {"alembic_version"} == _EXPECTED_TABLES
    assert "alembic_version" in _get_table_names()
