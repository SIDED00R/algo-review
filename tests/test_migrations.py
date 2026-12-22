"""Alembic 마이그레이션 — 빈 DB 와 alembic_version 없는 기존 DB 가 upgrade head 로 수렴하는지 확인한다."""

import pytest

# conftest 를 `tests.conftest` 로 임포트하면 pytest 가 이미 top-level `conftest` 로
# 올려 둔 것과 **다른 모듈 객체**가 생긴다(Settings() 재평가 포함). 지금은 두 값이
# 결정적이라 무해하지만, conftest 에 가변 상태가 생기면 두 사본이 갈린다.
from conftest import IS_POSTGRES, TABLES
from sqlalchemy import inspect, text

import db
from db.connection import dispose_engine, get_engine, open_session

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


@pytest.mark.skipif(
    IS_POSTGRES,
    reason="postgres 다리는 세션 전체가 DB 하나를 공유한다 — 테이블을 지우다 단정이 실패하면 뒤 테스트가 전부 무너진다.",
)
def test_run_migrations_legacy_db_without_version_creates_missing_tables():
    """alembic_version 없이 일부 테이블만 있는 기존 DB 가 upgrade 로 나머지 테이블 + stamp 를 얻는다."""
    # 완전한 스키마에서 최신 테이블(api_cache)과 stamp 를 지워 pre-alembic 상태로 되돌린다.
    with open_session(commit=True) as session:
        session.execute(text("DROP TABLE api_cache"))
        session.execute(text("DROP TABLE alembic_version"))
    dispose_engine()
    assert "api_cache" not in _get_table_names()
    assert "alembic_version" not in _get_table_names()

    db.run_migrations()

    names = _get_table_names()
    assert "api_cache" in names  # 누락됐던 테이블이 재생성됨
    assert "alembic_version" in names  # stamp 됨
    # baseline 이후 리비전도 이미 반영된 상태를 덮어쓰지 않고 통과해야 한다. 컬럼이 없으면 이 SELECT 가 실패한다.
    with open_session() as session:
        session.execute(text("SELECT language, problem_statement, space_complexity FROM reviews"))


def test_run_migrations_legacy_solved_history_key_stores_records_sharing_problem_id():
    """백준만 있던 때의 표는 기본키가 problem_id 하나다. CF 기록은 problem_id 가 모두 0 이라 하나만 남는다."""
    db.save_solved_problem(1000, "A+B", 1, ["수학"], code="print(1)", platform="boj", solved_at="")
    _restore_problem_id_primary_key()

    db.run_migrations()

    db.save_solved_problem(0, "Watermelon", 0, [], platform="codeforces", problem_reference="4A")
    db.save_solved_problem(0, "Way Too Long Words", 0, [], platform="codeforces", problem_reference="71A")
    problems = db.get_solved_history()["problems"]
    assert {problem["problem_reference"] for problem in problems} == {"1000", "4A", "71A"}
    assert db.get_solved_problem("boj", "1000")["code"] == "print(1)"


def _restore_problem_id_primary_key():
    """solved_history 를 옛 기본키로, 스키마 버전을 그것을 고치기 전으로 되돌린다."""
    if IS_POSTGRES:
        statements = [
            "ALTER TABLE solved_history DROP CONSTRAINT solved_history_pkey",
            "ALTER TABLE solved_history ADD PRIMARY KEY (problem_id)",
        ]
    else:
        # 옛 SQLite 표는 기본키가 이름 없이 컬럼 정의에 붙어 있다.
        statements = [
            "ALTER TABLE solved_history RENAME TO current_history",
            """CREATE TABLE solved_history (
                problem_id INTEGER PRIMARY KEY, title TEXT NOT NULL, tier INTEGER NOT NULL,
                tags TEXT NOT NULL DEFAULT '[]', code TEXT NOT NULL DEFAULT '', language TEXT NOT NULL DEFAULT '',
                imported_at TEXT NOT NULL, platform TEXT NOT NULL DEFAULT 'boj', problem_ref TEXT NOT NULL DEFAULT '',
                tier_name TEXT NOT NULL DEFAULT '', solved_at TEXT NOT NULL DEFAULT '')""",
            """INSERT INTO solved_history
                SELECT problem_id, title, tier, tags, code, language, imported_at, platform, problem_ref, tier_name,
                    solved_at FROM current_history""",
            "DROP TABLE current_history",
        ]
    with open_session(commit=True) as session:
        for statement in statements:
            session.execute(text(statement))
        session.execute(text("UPDATE alembic_version SET version_num = 'e7c3b9a1d528'"))
    dispose_engine()
