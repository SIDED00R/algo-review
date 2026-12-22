"""solved.ac v4 태그 이름 정리 마이그레이션(9d2e6b4a1c73).

v3 시절 저장된 BOJ 태그 이름이 v4 이름으로 바뀌지 않으면 추천의 이름→key 변환이 실패하고,
새로 저장되는 v4 이름과 태그 통계가 갈린다. BOJ 가 아닌 행은 같은 글자여도 건드리면 안 된다.
"""

import json
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import text

import db
from db.connection import open_session

_BEFORE = "f4b7c2e19d05"


def _run_alembic(action: str, target: str) -> None:
    root = Path(db.__file__).parent.parent
    config = Config(str(root / "alembic.ini"))
    config.set_main_option("script_location", str(root / "migrations"))
    getattr(command, action)(config, target)


def _get_review_tags(problem_reference: str, platform: str) -> list:
    with open_session() as session:
        raw = session.execute(
            text("SELECT tags FROM reviews WHERE problem_ref = :reference AND platform = :platform"),
            {"reference": problem_reference, "platform": platform},
        ).scalar_one()
    return json.loads(raw)


def _get_solved_tags(problem_reference: str) -> list:
    with open_session() as session:
        raw = session.execute(
            text("SELECT tags FROM solved_history WHERE problem_ref = :reference AND platform = 'boj'"),
            {"reference": problem_reference},
        ).scalar_one()
    return json.loads(raw)


def _insert_review(problem_id: int, tags: list, platform: str = "boj") -> None:
    # SQL 로 넣는다 — _BEFORE 스키마에는 그 뒤 리비전이 더한 컬럼이 없는데 ORM 은 그 컬럼까지 INSERT 한다.
    with open_session(commit=True) as session:
        session.execute(
            text(
                "INSERT INTO reviews (problem_id, platform, problem_ref, title, tier, tags, code,"
                " feedback, efficiency, created_at)"
                " VALUES (:id, :platform, :reference, 't', 5, :tags, 'x', 'f', 'good', '2026-01-01T00:00:00Z')"
            ),
            {
                "id": problem_id,
                "platform": platform,
                "reference": str(problem_id),
                "tags": json.dumps(tags, ensure_ascii=False),
            },
        )


def _insert_solved_problem(problem_id: int, tags: list) -> None:
    with open_session(commit=True) as session:
        session.execute(
            text(
                "INSERT INTO solved_history (problem_id, platform, problem_ref, title, tier, tags, imported_at)"
                " VALUES (:id, 'boj', :reference, 't', 5, :tags, '2026-01-01T00:00:00Z')"
            ),
            {"id": problem_id, "reference": str(problem_id), "tags": json.dumps(tags, ensure_ascii=False)},
        )


def test_rename_boj_tags_migration_v3_names_become_v4_names():
    _run_alembic("downgrade", _BEFORE)
    _insert_review(1000, ["그래프 이론", "수학", "그리디 알고리즘"])
    _insert_review(1001, ["브루트포스 알고리즘", "브루트포싱"])  # 새 이름이 이미 있으면 옛 이름만 사라진다
    _insert_review(1002, ["그래프 이론"], platform="codeforces")  # BOJ 가 아닌 행은 그대로
    _insert_solved_problem(2000, ["임의 정밀도 / 큰 수 연산", "트리에서의 다이나믹 프로그래밍", "utf-8 입력 처리"])
    _insert_solved_problem(2001, ["다이나믹 프로그래밍"])  # 바뀌지 않은 이름은 그대로

    _run_alembic("upgrade", "head")

    assert _get_review_tags("1000", "boj") == ["그래프", "수학", "그리디"]
    assert _get_review_tags("1001", "boj") == ["브루트포싱"]
    assert _get_review_tags("1002", "codeforces") == ["그래프 이론"]
    assert _get_solved_tags("2000") == ["임의 정밀도 및 큰 수 연산", "트리DP", "UTF-8 입력 처리"]  # 대소문자까지
    assert _get_solved_tags("2001") == ["다이나믹 프로그래밍"]
