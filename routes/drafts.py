import re

from fastapi import APIRouter, HTTPException

import db
from routes.api_schemas import DraftSaveRequest

router = APIRouter()

# 키 하나가 에디터 자리 하나다 — 문제 뷰어는 `{platform}:{reference}` (예: `codeforces:4A`, `leetcode:two-sum`),
# 언어별 풀이 모드는 `{platform}:{reference}:{language}` (예: `boj:1260:cpp`), 코드 리뷰 탭은 `review`.
# 이 값이 그대로 PK 가 된다. LeetCode slug 는 길어질 수 있어 상한을 넉넉히 둔다.
_KEY_PATTERN = re.compile(r"^[A-Za-z0-9:_-]{1,120}$")

# 홈의 '이어서 풀기'에 보일 개수 상한.
_UNFINISHED_DRAFT_LIMIT = 10


def _require_key(draft_key: str) -> str:
    if not _KEY_PATTERN.match(draft_key):
        raise HTTPException(status_code=400, detail="임시 저장 키 형식이 올바르지 않습니다.")
    return draft_key


@router.get("/api/drafts", response_model=None)
def list_unfinished_drafts() -> dict[str, list[dict]]:
    return {"drafts": db.get_unfinished_drafts(_UNFINISHED_DRAFT_LIMIT)}


@router.get("/api/drafts/{draft_key}", response_model=None)
def get_draft(draft_key: str) -> dict:
    key = _require_key(draft_key)
    draft = db.get_draft(key)
    # 없는 임시 저장본은 404 가 아니라 빈 값이다 — 프론트는 이것으로 '아직 없음' 과
    # '조회 실패' 를 구분한다.
    if draft is None:
        return {"key": key, "code": "", "language": "", "problem_input": "", "updated_at": None}
    return draft


@router.post("/api/drafts/{draft_key}", response_model=None)
def save_draft(draft_key: str, request: DraftSaveRequest) -> dict[str, str | None]:
    key = _require_key(draft_key)
    # 빈 코드는 삭제다 — updated_at 이 None 이면 저장본이 없다는 뜻이다.
    updated_at = db.save_draft(
        key, request.code, request.language, request.title, request.tier_name, request.problem_input
    )
    return {"key": key, "updated_at": updated_at}
