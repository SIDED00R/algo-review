"""code_drafts 테이블 CRUD — 에디터 임시 저장본. 키 형식은 db/tables.py 의 CodeDraft 에 있다."""

import logging

from sqlalchemy import exists, or_, select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import CodeDraft, LanguageSolution, Problem, Review
from definitions.difficulty_levels import build_level_name
from definitions.platforms import PLATFORMS
from timestamps import get_utc_now_iso

logger = logging.getLogger("uvicorn.error")


def get_draft(draft_key: str) -> dict | None:
    """저장본 하나. 없으면 None."""
    with open_session() as session:
        draft = session.get(CodeDraft, draft_key)
        if draft is None:
            return None
        return {
            "key": draft.draft_key,
            "code": draft.code,
            "language": draft.language,
            "problem_input": draft.problem_input,
            "updated_at": draft.updated_at,
        }


def get_unfinished_drafts(limit: int) -> list[dict]:
    """아직 끝내지 않은 임시 저장본을 최근 저장 순으로 돌려준다. 코드는 싣지 않는다.

    저장본은 문제를 끝낸 뒤에도 남는다. 일반 모드는 리뷰, 언어별 풀이 모드는 그 언어의 풀이 저장이 끝이고,
    그 뒤로 고치지 않은 저장본은 뺀다.

    Returns:
        저장본 목록. `solution_language` 는 언어별 풀이 모드의 언어이고 일반 모드면 빈 문자열이다.
    """
    problem_key = Review.platform + ":" + Review.problem_reference
    solution_key = (
        LanguageSolution.platform + ":" + LanguageSolution.problem_reference + ":" + LanguageSolution.language
    )
    select_statement = (
        select(CodeDraft.draft_key, CodeDraft.title, CodeDraft.tier_name, CodeDraft.language, CodeDraft.updated_at)
        .where(
            # 문제 키가 아닌 자리(코드 리뷰 탭의 `review`, 옛 `main`)는 뷰어로 열 문제가 없다.
            or_(*[CodeDraft.draft_key.startswith(f"{platform}:") for platform in PLATFORMS]),
            ~exists().where(problem_key == CodeDraft.draft_key, Review.created_at >= CodeDraft.updated_at),
            ~exists().where(solution_key == CodeDraft.draft_key, LanguageSolution.updated_at >= CodeDraft.updated_at),
        )
        .order_by(CodeDraft.updated_at.desc())
        .limit(limit)
    )
    with open_session() as session:
        rows = [dict(row) for row in session.execute(select_statement).mappings().all()]
        for row in rows:
            platform, problem_reference, *rest = row["draft_key"].split(":")
            row["platform"] = platform
            row["problem_reference"] = problem_reference
            row["solution_language"] = rest[0] if rest else ""
            # 제목을 함께 저장하기 전의 저장본은 제목과 난이도가 비어 있다.
            if not row["title"] and (problem := session.get(Problem, (platform, problem_reference))):
                row["title"] = problem.title
                row["tier_name"] = build_level_name(platform, problem.level)
    return rows


def _merge_draft(draft: dict) -> None:
    with open_session(commit=True) as session:
        session.merge(CodeDraft(**draft))


def save_draft(
    draft_key: str, code: str, language: str = "", title: str = "", tier_name: str = "", problem_input: str = ""
) -> str | None:
    """임시 저장본을 upsert 하고 저장 시각을 돌려준다. 코드가 비면 지우고 None 을 돌려준다."""
    if not code.strip():
        _delete_draft(draft_key)
        return None
    now = get_utc_now_iso()
    draft = {
        "draft_key": draft_key,
        "code": code,
        "language": language,
        "title": title,
        "tier_name": tier_name,
        "problem_input": problem_input,
        "updated_at": now,
    }
    try:
        _merge_draft(draft)
    except IntegrityError as e:
        logger.warning("임시 저장 키 충돌, 다시 저장한다 (시도 1/2): %s", e)
        _merge_draft(draft)
    return now


def _delete_draft(draft_key: str) -> None:
    with open_session(commit=True) as session:
        draft = session.get(CodeDraft, draft_key)
        if draft is not None:
            session.delete(draft)
