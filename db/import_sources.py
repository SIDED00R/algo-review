"""import_sources 테이블 CRUD — 앱을 열 때 하루 한 번 새 기록을 가져올 계정. 플랫폼마다 하나다.

계정 이름(핸들·사용자 이름·저장소)만 담는다. 키·토큰·세션 쿠키는 담지 않는다.
"""

from sqlalchemy import delete, select, update
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import ImportSource
from timestamps import get_utc_now_iso


def _merge_source(source: dict) -> None:
    with open_session(commit=True) as session:
        session.merge(ImportSource(**source))


def save_import_source(platform: str, account: str, import_count: int = 0) -> None:
    """방금 직접 가져온 계정을 등록한다. 다음 자동 가져오기는 지금부터 하루 뒤다."""
    source = {
        "platform": platform,
        "account": account,
        "import_count": import_count,
        "attempted_at": get_utc_now_iso(),
        "last_error": "",
    }
    try:
        _merge_source(source)
    except IntegrityError:
        # merge 는 SELECT 후 없으면 INSERT 다. 재시도 시점에는 행이 있어 UPDATE 가 된다.
        _merge_source(source)


def get_import_sources() -> list[dict]:
    with open_session() as session:
        sources = session.scalars(select(ImportSource).order_by(ImportSource.platform)).all()
        return [
            {
                "platform": source.platform,
                "account": source.account,
                "import_count": source.import_count,
                "attempted_at": source.attempted_at,
                "last_error": source.last_error,
            }
            for source in sources
        ]


def claim_import_source(platform: str, attempted_before: str) -> dict | None:
    """마지막 시도가 attempted_before 보다 앞이면 이번 차례를 **선점**하고 그 계정을 돌려준다.

    조회와 갱신을 한 UPDATE 로 묶는다 — 나누면 탭 여러 개가 함께 열렸을 때 같은 가져오기가 겹쳐 돈다.
    """
    with open_session(commit=True) as session:
        row = (
            session.execute(
                update(ImportSource)
                .where(ImportSource.platform == platform, ImportSource.attempted_at < attempted_before)
                .values(attempted_at=get_utc_now_iso())
                .returning(ImportSource.account, ImportSource.import_count)
            )
            .mappings()
            .first()
        )
    return dict(row) if row is not None else None


def set_import_source_error(platform: str, message: str) -> None:
    """마지막 자동 가져오기의 실패 이유. 성공했으면 빈 문자열이다."""
    with open_session(commit=True) as session:
        session.execute(update(ImportSource).where(ImportSource.platform == platform).values(last_error=message))


def delete_import_source(platform: str) -> None:
    with open_session(commit=True) as session:
        session.execute(delete(ImportSource).where(ImportSource.platform == platform))
