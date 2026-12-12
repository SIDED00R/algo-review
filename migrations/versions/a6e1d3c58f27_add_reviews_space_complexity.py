"""add reviews.space_complexity

Revision ID: a6e1d3c58f27
Revises: 9d2e6b4a1c73
Create Date: 2026-12-13 01:00:00.000000

리뷰 결과에 공간복잡도를 따로 담는다. 이 컬럼 전에 저장된 리뷰는 빈 문자열이 되고,
화면은 빈 값을 숨긴다.

alembic_version 이 없던 기존 DB 는 baseline 부터 다시 실행되므로 컬럼이 이미 있을 수 있다 —
baseline 의 if_not_exists 와 같은 정신으로 존재 여부를 확인하고 방어한다(SQLite 는
ADD COLUMN IF NOT EXISTS 를 지원하지 않는다).
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = 'a6e1d3c58f27'
down_revision: str | None = '9d2e6b4a1c73'
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_space_complexity_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns('reviews')
    return any(column["name"] == "space_complexity" for column in columns)


def upgrade() -> None:
    if not _has_space_complexity_column():
        op.add_column('reviews',
                      sa.Column('space_complexity', sa.Text(), server_default=sa.text("('')"),
                                nullable=False))


def downgrade() -> None:
    if _has_space_complexity_column():
        # batch 모드로 감싼다 — 구 SQLite(3.35 미만)는 DROP COLUMN 을 지원하지 않는다.
        with op.batch_alter_table('reviews') as batch_op:
            batch_op.drop_column('space_complexity')
