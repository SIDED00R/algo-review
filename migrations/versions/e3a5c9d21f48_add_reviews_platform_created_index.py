"""add idx_reviews_platform_created

Revision ID: e3a5c9d21f48
Revises: d7f2b45c81a3
Create Date: 2026-08-22 15:00:00.000000

`get_review_history` 가 쓰는 인덱스다(이유는 db/tables.py 의 idx_reviews_platform_created).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "e3a5c9d21f48"
down_revision: str | None = "d7f2b45c81a3"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_INDEX = "idx_reviews_platform_created"


def _has_index() -> bool:
    names = {index["name"] for index in sa.inspect(op.get_bind()).get_indexes("reviews")}
    return _INDEX in names


def upgrade() -> None:
    # 인스턴스 둘이 동시에 올릴 수 있어 이미 있으면 건너뛴다.
    if not _has_index():
        op.create_index(_INDEX, "reviews", ["platform", "created_at"])


def downgrade() -> None:
    if _has_index():
        op.drop_index(_INDEX, table_name="reviews")
