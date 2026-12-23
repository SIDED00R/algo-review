"""add weakness_embeddings

Revision ID: c2e8b4d7a915
Revises: f1a7c4e2b896
Create Date: 2026-12-23 10:00:00.000000

리뷰의 '개선할 점' 문장을 임베딩한 벡터를 담는 표를 더한다. PostgreSQL 은 pgvector 확장을 먼저 켠다.

alembic_version 이 없던 기존 DB 는 baseline 부터 다시 실행되고 인스턴스 둘이 동시에 올릴 수도 있다 —
이미 있는지 확인하고 만든다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from pgvector.sqlalchemy import VECTOR

revision: str = "c2e8b4d7a915"
down_revision: str | None = "f1a7c4e2b896"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    if op.get_bind().dialect.name == "postgresql":
        op.execute("CREATE EXTENSION IF NOT EXISTS vector")
    op.create_table(
        "weakness_embeddings",
        sa.Column("review_id", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("position", sa.Integer(), autoincrement=False, nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("embedding", VECTOR(768), nullable=False),
        sa.PrimaryKeyConstraint("review_id", "position"),
        if_not_exists=True,
    )


def downgrade() -> None:
    op.drop_table("weakness_embeddings", if_exists=True)
