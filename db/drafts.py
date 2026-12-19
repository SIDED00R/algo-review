"""code_drafts 테이블 CRUD — 에디터 임시 저장본.

키 하나가 에디터 자리 하나다(문제 뷰어 `{platform}:{ref}`, 언어별 풀이 모드 `{platform}:{ref}:{language}`).
빈 코드는 저장하지 않고 행을 지운다.
"""

from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import CodeDraft
from timestamps import get_utc_now_iso


def get_draft(draft_key: str) -> dict | None:
    with open_session() as session:
        draft = session.get(CodeDraft, draft_key)
        if draft is None:
            return None
        return {
            "key": draft.draft_key,
            "code": draft.code,
            "language": draft.language,
            "updated_at": draft.updated_at,
        }


def _merge_draft(draft_key: str, code: str, language: str, now: str) -> None:
    with open_session(commit=True) as session:
        session.merge(CodeDraft(draft_key=draft_key, code=code, language=language, updated_at=now))


def save_draft(draft_key: str, code: str, language: str = "") -> str | None:
    """임시 저장본을 upsert 하고 저장 시각을 돌려준다. 코드가 비면 지우고 None 을 돌려준다."""
    if not code.strip():
        delete_draft(draft_key)
        return None
    now = get_utc_now_iso()
    try:
        _merge_draft(draft_key, code, language, now)
    except IntegrityError:
        # merge 는 SELECT 후 없으면 INSERT 다. 재시도 시점에는 행이 있어 UPDATE 가 된다.
        _merge_draft(draft_key, code, language, now)
    return now


def delete_draft(draft_key: str) -> None:
    with open_session(commit=True) as session:
        draft = session.get(CodeDraft, draft_key)
        if draft is not None:
            session.delete(draft)
