"""rename BOJ tag names to solved.ac v4 names

Revision ID: 9d2e6b4a1c73
Revises: f4b7c2e19d05
Create Date: 2026-12-03 23:00:00.000000

solved.ac API v4 에서 태그 한국어 이름 일부가 바뀌었다. v3 시절 저장된 BOJ 행(reviews·solved_history)의
태그 이름을 v4 이름으로 바꾼다 — 안 바꾸면 추천의 이름→key 변환이 실패해 그 태그의 추천이 빠지고,
새로 저장되는 v4 이름과 태그 통계가 갈린다.

변환표는 운영·로컬 DB 에 있던 이름 중 v4 한국어 이름과 대소문자까지 다른 것이다(로컬의 데모 시드 이름
`BFS`·`DFS` 는 제외). 각 쌍은 그 이름이 든 행의 문제를 v4 로 다시 조회했을 때 그 행에 없는 v4 태그가
새 이름 하나뿐이었다(`소수 판별` 은 후보가 둘이라 v4 태그 prime_test 의 별칭으로 정했다).
tag_stats 는 reviews 의 캐시라 건드리지 않는다 — 기동 후 첫 get_tag_statistics() 가 전면 재계산한다.
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "9d2e6b4a1c73"
down_revision: str | None = "f4b7c2e19d05"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_RENAMES = {
    "값 / 좌표 압축": "값 및 좌표 압축",
    "그래프 이론": "그래프",
    "그리디 알고리즘": "그리디",
    "덱을 이용한 다이나믹 프로그래밍": "덱을 이용한 DP",
    "브루트포스 알고리즘": "브루트포싱",
    "비트필드를 이용한 다이나믹 프로그래밍": "비트필드를 이용한 DP",
    # solved.ac 이름이 아니라 데모 시드(demo_seed.py)의 이름이다 — v4 prime_test 의 별칭에 있다.
    "소수 판별": "소수 판정",
    "오일러 지표 (χ=V-E+F)": "V-E+F",
    "임의 정밀도 / 큰 수 연산": "임의 정밀도 및 큰 수 연산",
    "트리에서의 다이나믹 프로그래밍": "트리DP",
    # 대소문자만 바뀌었다 — 이름→key 변환은 되지만(소문자 비교) 통계는 이름 문자열 그대로 세어 갈린다.
    "utf-8 입력 처리": "UTF-8 입력 처리",
}

# 표마다 행을 가리키는 키. solved_history 는 (platform, problem_ref) 가 기본키다.
_TABLE_KEYS = {"reviews": ("id",), "solved_history": ("platform", "problem_ref")}


def _rename_tags(tags: list) -> list:
    """옛 이름을 새 이름으로 바꾼다. 새 이름이 이미 목록에 있으면 옛 이름은 지운다(중복 방지)."""
    result = []
    for name in tags:
        new_name = _RENAMES.get(name)
        if new_name is None:
            result.append(name)
        elif new_name not in tags and new_name not in result:
            result.append(new_name)
    return result


def upgrade() -> None:
    connection = op.get_bind()
    for table, keys in _TABLE_KEYS.items():
        columns = ", ".join(keys)
        rows = (
            connection.execute(sa.text(f"SELECT {columns}, tags FROM {table} WHERE platform = 'boj'")).mappings().all()
        )
        where = " AND ".join(f"{key} = :{key}" for key in keys)
        for row in rows:
            try:
                tags = json.loads(row["tags"] or "[]")
            except ValueError:
                continue  # 깨진 JSON 은 이 마이그레이션이 고칠 대상이 아니다 — 건드리지 않는다
            if not isinstance(tags, list):
                continue
            new_tags = _rename_tags(tags)
            if new_tags != tags:
                connection.execute(
                    sa.text(f"UPDATE {table} SET tags = :tags WHERE {where}"),
                    {"tags": json.dumps(new_tags, ensure_ascii=False), **{key: row[key] for key in keys}},
                )


def downgrade() -> None:
    # 되돌리지 않는다. 업그레이드 뒤 새 리뷰도 v4 이름으로 저장되므로, 이름을 옛것으로 돌리면
    # 그 행들까지 바뀌어 다시 추천의 이름→key 변환이 실패한다.
    pass
