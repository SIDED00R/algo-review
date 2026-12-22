"""change solved_history primary key from problem_id to (platform, problem_ref)

Revision ID: a3d8f05b6c17
Revises: e7c3b9a1d528
Create Date: 2026-12-22 21:00:00.000000

백준만 있던 때 만들어진 DB(운영 포함)는 기본키가 problem_id 하나로 남아 있다. baseline 은 표가 이미 있으면
건너뛰어 고치지 못했다. Codeforces 기록은 problem_id 가 모두 0 이라 하나만 저장되고, LeetCode 번호는 백준
번호와 겹치면 저장되지 않는다. 저장 함수는 중복으로 보고 넘어가 오류도 나지 않는다.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "a3d8f05b6c17"
down_revision: str | None = "e7c3b9a1d528"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_PRIMARY_KEY = ["platform", "problem_ref"]
_PRIMARY_KEY_NAME = "solved_history_pkey"


def upgrade() -> None:
    current = sa.inspect(op.get_bind()).get_pk_constraint("solved_history")
    if set(current["constrained_columns"]) == set(_PRIMARY_KEY):
        return
    # SQLite 의 옛 기본키는 이름이 없어 뗄 수 없다. naming_convention 이 읽어 올 때 이름을 붙인다.
    with op.batch_alter_table("solved_history", naming_convention={"pk": _PRIMARY_KEY_NAME}) as batch_operations:
        batch_operations.drop_constraint(current["name"] or _PRIMARY_KEY_NAME, type_="primary")
        batch_operations.create_primary_key(_PRIMARY_KEY_NAME, _PRIMARY_KEY)
        # SQLite 의 INTEGER PRIMARY KEY 는 NOT NULL 없이 만들어져 있다.
        batch_operations.alter_column("problem_id", existing_type=sa.Integer(), nullable=False)


def downgrade() -> None:
    """되돌리지 않는다 — problem_id 는 겹치는 값이라 기본키가 될 수 없고, 이전 코드도 새 기본키로 동작한다."""
