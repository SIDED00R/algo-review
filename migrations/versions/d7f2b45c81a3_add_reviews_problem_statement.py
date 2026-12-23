"""add reviews.problem_statement

Revision ID: d7f2b45c81a3
Revises: c4d9a1f70b32
Create Date: 2026-08-21 20:00:00.000000

'지난 제출 불러오기' 로 리뷰 폼을 복원할 때 문제 설명 칸도 채운다. 리뷰를 저장할 때 사용자가 붙여 넣은
원문을 담는다 — 서버가 스크래핑한 본문은 재제출 시 resolve_statement 가 다시 해석한다.
컬럼이 이미 있으면 건너뛴다(이유는 baseline).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "d7f2b45c81a3"
down_revision: str | None = "c4d9a1f70b32"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _has_problem_statement_column() -> bool:
    columns = sa.inspect(op.get_bind()).get_columns("reviews")
    return any(column["name"] == "problem_statement" for column in columns)


def upgrade() -> None:
    if not _has_problem_statement_column():
        op.add_column(
            "reviews", sa.Column("problem_statement", sa.Text(), server_default=sa.text("('')"), nullable=False)
        )


def downgrade() -> None:
    if _has_problem_statement_column():
        # batch 모드로 감싼다 — 구 SQLite(3.35 미만)는 DROP COLUMN 을 지원하지 않는다.
        with op.batch_alter_table("reviews") as batch_operations:
            batch_operations.drop_column("problem_statement")
