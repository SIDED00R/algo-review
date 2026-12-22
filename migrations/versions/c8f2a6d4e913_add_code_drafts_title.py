"""add code_drafts.title, code_drafts.tier_name

Revision ID: c8f2a6d4e913
Revises: b5d8e3f1a724
Create Date: 2026-12-22 15:00:00.000000

임시 저장 목록(홈의 '이어서 풀기')이 문제 제목과 난이도를 보이게 저장본에 함께 담는다. 이 컬럼 전에
저장된 행은 빈 문자열이고, 화면은 문제 번호만 보인다.

alembic_version 이 없던 기존 DB 는 baseline 부터 다시 실행되므로 컬럼이 이미 있을 수 있다 — 있는지
확인하고 만든다(SQLite 는 ADD COLUMN IF NOT EXISTS 를 지원하지 않는다).
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "c8f2a6d4e913"
down_revision: str | None = "b5d8e3f1a724"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_NEW_COLUMNS = ("title", "tier_name")


def _get_column_names() -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns("code_drafts")}


def upgrade() -> None:
    existing = _get_column_names()
    for name in _NEW_COLUMNS:
        if name not in existing:
            op.add_column("code_drafts", sa.Column(name, sa.Text(), server_default=sa.text("('')"), nullable=False))


def downgrade() -> None:
    existing = _get_column_names()
    # batch 모드로 감싼다 — 구 SQLite(3.35 미만)는 DROP COLUMN 을 지원하지 않는다.
    with op.batch_alter_table("code_drafts") as batch_operations:
        for name in _NEW_COLUMNS:
            if name in existing:
                batch_operations.drop_column(name)
