"""add language_solutions

Revision ID: b5d8e3f1a724
Revises: a6e1d3c58f27
Create Date: 2026-12-19 15:00:00.000000

리뷰한 문제를 다른 언어로 다시 푼 풀이를 담는 표. 문제·언어마다 한 행이다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "b5d8e3f1a724"
down_revision: str | None = "a6e1d3c58f27"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    # 인스턴스 두 개가 동시에 올릴 수 있다 — baseline 과 같은 정신으로 방어한다.
    op.create_table(
        "language_solutions",
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("problem_ref", sa.Text(), nullable=False),
        sa.Column("language", sa.Text(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("created_at", sa.Text(), nullable=False),
        sa.Column("updated_at", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("platform", "problem_ref", "language"),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_table("language_solutions", if_exists=True)
