"""검색어 조건. 리뷰 기록·가져온 기록·문제 목록이 함께 쓴다."""

from sqlalchemy import ColumnElement, SQLColumnExpression, func, or_


def build_search_filter(columns: tuple[SQLColumnExpression[str], ...], query: str) -> ColumnElement[bool]:
    """columns 가운데 하나라도 query 를 담은 행을 고르는 조건.

    검색 판정은 여기 한 곳에만 둔다. 대소문자 무시는 `lower()` 로 방언 차이를 없앤다
    (Postgres 의 ILIKE 는 SQLite 에 없다).
    """
    raw = (query or "").strip().lower().replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    needle = f"%{raw}%"
    return or_(*[func.lower(column).like(needle, escape="\\") for column in columns])
