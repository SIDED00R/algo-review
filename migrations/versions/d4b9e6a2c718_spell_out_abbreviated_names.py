"""spell out abbreviated table, column and cache key names

Revision ID: d4b9e6a2c718
Revises: c2e8b4d7a915
Create Date: 2026-12-23 15:00:00.000000

줄여 쓴 표, 열, 인덱스, api_cache 키를 온전한 이름으로 바꾼다. 저장된 번역과 LeetCode 로그인 값은 새 키로 옮긴다.
LeetCode 문제 목록은 안의 필드 이름도 바뀌어 옮기지 않고 지운다(하루짜리 캐시라 다음 요청이 다시 받는다).
이미 바뀐 이름은 건너뛴다(이유는 baseline).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d4b9e6a2c718"
down_revision: str | None = "c2e8b4d7a915"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE_RENAMES = [("tag_stats", "tag_statistics")]
# (표, 옛 열, 새 열)
_COLUMN_RENAMES = [
    ("reviews", "problem_ref", "problem_reference"),
    ("solved_history", "problem_ref", "problem_reference"),
    ("saved_problems", "problem_ref", "problem_reference"),
    ("recommendation_feedback", "problem_ref", "problem_reference"),
    ("problem_marks", "problem_ref", "problem_reference"),
    ("problem_hints", "problem_ref", "problem_reference"),
    ("language_solutions", "problem_ref", "problem_reference"),
    ("problems", "problem_ref", "problem_reference"),
    ("github_settings", "target_repo", "target_repository"),
]
# (표, 옛 인덱스, 새 인덱스)
_INDEX_RENAMES = [
    ("reviews", "idx_reviews_platform_ref", "idx_reviews_platform_reference"),
    ("solved_history", "idx_solved_platform_ref", "idx_solved_platform_reference"),
]
_CACHE_KEY_PREFIX_RENAMES = [
    ("viewer:v1:cf:", "viewer:v1:codeforces:"),
    ("viewer:v1:lc:", "viewer:v1:leetcode:"),
    ("lc:judge-session:v1", "leetcode:judge-session:v1"),
]


def upgrade() -> None:
    for old, new in _TABLE_RENAMES:
        _rename_table(old, new)
    for table, old, new in _COLUMN_RENAMES:
        _rename_column(table, old, new)
    for table, old, new in _INDEX_RENAMES:
        _replace_index(table, old, new, "problem_reference")
    for old, new in _CACHE_KEY_PREFIX_RENAMES:
        _move_cache_keys(old, new)
    op.execute("DELETE FROM api_cache WHERE cache_key = 'lc:problemset:v1'")


def downgrade() -> None:
    for old, new in _TABLE_RENAMES:
        _rename_table(new, old)
    for table, old, new in _COLUMN_RENAMES:
        _rename_column(table, new, old)
    for table, old, new in _INDEX_RENAMES:
        _replace_index(table, new, old, "problem_ref")
    for old, new in _CACHE_KEY_PREFIX_RENAMES:
        _move_cache_keys(new, old)
    op.execute("DELETE FROM api_cache WHERE cache_key = 'leetcode:problemset:v2'")


def _rename_table(old: str, new: str) -> None:
    if sa.inspect(op.get_bind()).has_table(old):
        op.rename_table(old, new)


def _rename_column(table: str, old: str, new: str) -> None:
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}
    if old in columns:
        op.alter_column(table, old, new_column_name=new)


def _replace_index(table: str, old: str, new: str, reference_column: str) -> None:
    op.drop_index(old, table_name=table, if_exists=True)
    op.create_index(new, table, ["platform", reference_column], if_not_exists=True)


def _move_cache_keys(old_prefix: str, new_prefix: str) -> None:
    """키의 앞부분만 바꾼다. DB 가 꺼진 채 새 앱이 먼저 떠 새 키로 저장해 둔 것이 있으면 그쪽이 최신이라 옛 행을 지운다."""
    parameters = {"old": f"{old_prefix}%", "new": new_prefix, "start": len(old_prefix) + 1}
    connection = op.get_bind()
    connection.execute(
        sa.text(
            "DELETE FROM api_cache WHERE cache_key LIKE :old"
            " AND :new || substr(cache_key, :start) IN (SELECT cache_key FROM api_cache)"
        ),
        parameters,
    )
    connection.execute(
        sa.text("UPDATE api_cache SET cache_key = :new || substr(cache_key, :start) WHERE cache_key LIKE :old"),
        parameters,
    )
