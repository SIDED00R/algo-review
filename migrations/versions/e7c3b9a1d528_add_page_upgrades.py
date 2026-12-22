"""add reports, saved_problems, recommendation_feedback, problem_marks, problem_hints, import_sources

Revision ID: e7c3b9a1d528
Revises: c8f2a6d4e913
Create Date: 2026-12-22 20:00:00.000000

탭마다 화면에서 사라지던 것(리포트, 나중에 풀 문제, 추천 반응, 메모·즐겨찾기·복습, 힌트, 자동 가져오기 대상)을
담는 표와, 리뷰의 풀이 시간·실제로 푼 시각, 코드 리뷰 탭 저장본의 문제 번호 컬럼을 더한다.

alembic_version 이 없던 기존 DB 는 baseline 부터 다시 실행되고 인스턴스 둘이 동시에 올릴 수도 있다 —
표와 컬럼이 이미 있는지 확인하고 만든다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e7c3b9a1d528"
down_revision: str | None = "c8f2a6d4e913"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_TABLES = (
    "import_sources",
    "problem_hints",
    "problem_marks",
    "recommendation_feedback",
    "saved_problems",
    "reports",
)


def _build_text_column(name: str, default: str = "") -> sa.Column:
    return sa.Column(name, sa.Text(), server_default=sa.text(f"('{default}')"), nullable=False)


def _build_new_columns() -> tuple[tuple[str, sa.Column], ...]:
    """(표, 컬럼). Column 객체는 한 표에만 붙을 수 있어 부를 때마다 새로 만든다."""
    return (
        ("reviews", sa.Column("solve_seconds", sa.Integer(), server_default=sa.text("0"), nullable=False)),
        ("reviews", _build_text_column("solved_at")),
        ("solved_history", _build_text_column("solved_at")),
        ("code_drafts", _build_text_column("problem_input")),
    )


def _get_column_names(table: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table)}


def _create_report_table() -> None:
    op.create_table(
        "reports",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        _build_text_column("weak_tags", "[]"),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        if_not_exists=True,
    )
    op.create_index("idx_reports_platform_created", "reports", ["platform", "created_at"], if_not_exists=True)


def _create_problem_tables() -> None:
    """문제 하나에 한 행(힌트는 단계마다 한 행)인 표들."""
    problem_key = (("platform", sa.Text()), ("problem_ref", sa.Text()))

    def create(name: str, *columns: sa.Column, extra_key: tuple[str, ...] = ()) -> None:
        op.create_table(
            name,
            *[sa.Column(column, column_type, nullable=False) for column, column_type in problem_key],
            *columns,
            sa.PrimaryKeyConstraint("platform", "problem_ref", *extra_key),
            if_not_exists=True,
        )

    create(
        "saved_problems",
        sa.Column("problem_id", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        _build_text_column("tier_name"),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    create(
        "recommendation_feedback",
        sa.Column("feedback", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
    )
    create(
        "problem_marks",
        _build_text_column("note"),
        sa.Column("is_favorite", sa.Integer(), server_default=sa.text("0"), nullable=False),
        _build_text_column("repeated_at", "[]"),
    )
    create(
        "problem_hints",
        sa.Column("step", sa.Integer(), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        extra_key=("step",),
    )


def upgrade() -> None:
    _create_report_table()
    _create_problem_tables()
    op.create_table(
        "import_sources",
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("account", sa.Text(), nullable=False),
        sa.Column("import_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("attempted_at", sa.Text(), nullable=False),
        _build_text_column("last_error"),
        sa.PrimaryKeyConstraint("platform"),
        if_not_exists=True,
    )
    for table, column in _build_new_columns():
        if column.name not in _get_column_names(table):
            op.add_column(table, column)


def downgrade() -> None:
    for table, column in _build_new_columns():
        if column.name in _get_column_names(table):
            # batch 모드로 감싼다 — 구 SQLite(3.35 미만)는 DROP COLUMN 을 지원하지 않는다.
            with op.batch_alter_table(table) as batch_operations:
                batch_operations.drop_column(column.name)
    for table in _NEW_TABLES:
        op.drop_table(table, if_exists=True)
