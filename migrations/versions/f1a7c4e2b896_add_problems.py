"""add problems, problem_catalogs

Revision ID: f1a7c4e2b896
Revises: a3d8f05b6c17
Create Date: 2026-12-22 23:00:00.000000

세 사이트의 문제 목록과, 사이트마다 목록을 다시 확인할 시각을 담는 표를 더한다.
추천이 이 목록을 읽으므로 외부 검색 결과를 담던 캐시(`pool:v1:`)는 지운다.

alembic_version 이 없던 기존 DB 는 baseline 부터 다시 실행되고 인스턴스 둘이 동시에 올릴 수도 있다 —
표가 이미 있는지 확인하고 만든다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "f1a7c4e2b896"
down_revision: str | None = "a3d8f05b6c17"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "problems",
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("problem_ref", sa.Text(), nullable=False),
        sa.Column("problem_id", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("level", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("tags", sa.Text(), server_default=sa.text("('[]')"), nullable=False),
        sa.Column("tag_keys", sa.Text(), server_default=sa.text("('[]')"), nullable=False),
        sa.Column("solved_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.PrimaryKeyConstraint("platform", "problem_ref"),
        if_not_exists=True,
    )
    op.create_index("idx_problems_platform_level", "problems", ["platform", "level"], if_not_exists=True)
    op.create_index("idx_problems_platform_id", "problems", ["platform", "problem_id"], if_not_exists=True)
    op.create_table(
        "problem_catalogs",
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("next_check_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("platform"),
        if_not_exists=True,
    )
    op.execute("DELETE FROM api_cache WHERE cache_key LIKE 'pool:v1:%'")


def downgrade() -> None:
    op.drop_table("problem_catalogs", if_exists=True)
    op.drop_table("problems", if_exists=True)
