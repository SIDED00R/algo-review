"""테스트 DB 격리 가드가 막는 대상.

이 가드가 무너지면 스위트의 DROP TABLE·전 테이블 DELETE 가 실DB 로 나간다. 가드에 구멍이
있어도 다른 어떤 테스트도 빨강이 되지 않는다.
"""

import pathlib
import tempfile

import pytest
from conftest import assert_disposable_target
from sqlalchemy import make_url

_TEMPORARY_DIRECTORY = pathlib.Path(tempfile.gettempdir()).resolve()
_REPOSITORY_ROOT = pathlib.Path(__file__).resolve().parent.parent


def _build_sqlite_url(path) -> str:
    return f"sqlite:///{pathlib.Path(path).as_posix()}"


def test_assert_disposable_target_name_merely_containing_test_raises():
    """`"test" in 파일명` 부분일치로 판정하면 `.env` 의 contest.db 같은 실파일이 DROP 대상이 된다."""
    with pytest.raises(RuntimeError):
        assert_disposable_target(make_url(_build_sqlite_url(_TEMPORARY_DIRECTORY / "contest.db")))


def test_assert_disposable_target_test_db_inside_repository_raises():
    """이름이 맞아도 리포 안이면 실데이터로 본다."""
    with pytest.raises(RuntimeError):
        assert_disposable_target(make_url(_build_sqlite_url(_REPOSITORY_ROOT / "test.db")))


def test_assert_disposable_target_remote_postgres_host_raises():
    with pytest.raises(RuntimeError):
        assert_disposable_target(make_url("postgresql+psycopg2://u:p@prod-host/test"))


def test_assert_disposable_target_non_test_postgres_database_raises():
    with pytest.raises(RuntimeError):
        assert_disposable_target(make_url("postgresql+psycopg2://u:p@localhost/realdb"))
