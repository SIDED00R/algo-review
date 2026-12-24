"""language_solutions 테이블 CRUD — 리뷰한 문제를 다른 언어로 다시 푼 풀이. 문제·언어마다 최신 하나다."""

import logging

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import LanguageSolution
from timestamps import get_utc_now_iso

logger = logging.getLogger("uvicorn.error")


def _serialize_solution(solution: LanguageSolution) -> dict:
    return {
        "language": solution.language,
        "code": solution.code,
        "created_at": solution.created_at,
        "updated_at": solution.updated_at,
    }


def get_language_solutions(platform: str, problem_reference: str) -> list[dict]:
    """문제의 언어별 풀이를 최근 저장 순으로 돌려준다."""
    with open_session() as session:
        solutions = session.scalars(
            select(LanguageSolution)
            .where(LanguageSolution.platform == platform, LanguageSolution.problem_reference == problem_reference)
            .order_by(LanguageSolution.updated_at.desc())
        ).all()
        return [_serialize_solution(solution) for solution in solutions]


def get_language_solution(platform: str, problem_reference: str, language: str) -> dict | None:
    """그 언어로 저장한 풀이 하나를 돌려준다. 없으면 None."""
    with open_session() as session:
        solution = session.get(LanguageSolution, (platform, problem_reference, language))
        return None if solution is None else _serialize_solution(solution)


def _upsert_language_solution(platform: str, problem_reference: str, language: str, code: str, now: str) -> None:
    # merge 를 쓰지 않는다 — 처음 저장한 시각(created_at)까지 덮는다.
    with open_session(commit=True) as session:
        solution = session.get(LanguageSolution, (platform, problem_reference, language))
        if solution is None:
            session.add(
                LanguageSolution(
                    platform=platform,
                    problem_reference=problem_reference,
                    language=language,
                    code=code,
                    created_at=now,
                    updated_at=now,
                )
            )
            return
        solution.code = code
        solution.updated_at = now


def save_language_solution(platform: str, problem_reference: str, language: str, code: str) -> str:
    """그 언어의 풀이를 덮어쓰고 저장 시각을 돌려준다. 다른 언어의 풀이는 건드리지 않는다."""
    now = get_utc_now_iso()
    try:
        _upsert_language_solution(platform, problem_reference, language, code, now)
    except IntegrityError as e:
        # 같은 언어의 첫 저장이 동시에 오면 늦은 INSERT 가 키에 걸린다. 다시 읽으면 갱신이 된다.
        logger.warning("언어별 풀이 키 충돌, 다시 저장한다 (시도 1/2): %s", e)
        _upsert_language_solution(platform, problem_reference, language, code, now)
    return now
