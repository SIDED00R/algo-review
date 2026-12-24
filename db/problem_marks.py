"""problem_marks 테이블 CRUD — 리뷰한 문제에 사용자가 남긴 메모·즐겨찾기·복습 기록. 문제마다 한 행이다."""

import json
import logging
from collections.abc import Callable

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db.connection import open_session
from db.tables import ProblemMark, Review
from timestamps import get_utc_now_iso

logger = logging.getLogger("uvicorn.error")


def _update_mark(platform: str, problem_reference: str, apply: Callable[[ProblemMark], None]) -> None:
    """행을 읽어(없으면 만들어) apply(행) 로 고친다. 동시에 만들어져 겹치면 한 번 더 한다."""
    for is_last_try in (False, True):
        try:
            with open_session(commit=True) as session:
                mark = session.get(ProblemMark, (platform, problem_reference), with_for_update=True)
                if mark is None:
                    mark = ProblemMark(
                        platform=platform,
                        problem_reference=problem_reference,
                        note="",
                        is_favorite=0,
                        repeated_at="[]",
                    )
                    session.add(mark)
                apply(mark)
            return
        except IntegrityError as e:
            if is_last_try:
                raise
            logger.warning("문제 메모 키 충돌, 다시 저장한다 (시도 1/2): %s", e)


def save_problem_mark(platform: str, problem_reference: str, note: str | None, is_favorite: bool | None) -> None:
    """메모와 즐겨찾기를 저장한다. None 인 값은 그대로 둔다 — 즐겨찾기만 눌렀을 때 메모를 지우지 않는다."""

    def apply(mark: ProblemMark) -> None:
        if note is not None:
            mark.note = note
        if is_favorite is not None:
            mark.is_favorite = int(is_favorite)

    _update_mark(platform, problem_reference, apply)


def add_problem_repeat(platform: str, problem_reference: str) -> None:
    """지금 복습했다고 남긴다."""
    _update_mark(platform, problem_reference, _append_repeat)


def _append_repeat(mark: ProblemMark) -> None:
    mark.repeated_at = json.dumps([*json.loads(mark.repeated_at), get_utc_now_iso()])


def get_problem_mark(platform: str, problem_reference: str) -> dict:
    """문제에 남긴 메모와 즐겨찾기를 돌려준다. 남긴 것이 없으면 빈 메모와 즐겨찾기 해제 상태다."""
    with open_session() as session:
        mark = session.get(ProblemMark, (platform, problem_reference))
        if mark is None:
            return {"note": "", "is_favorite": False}
        return {"note": mark.note, "is_favorite": bool(mark.is_favorite)}


def get_study_times() -> list[dict]:
    """리뷰한 문제마다 메타와 공부한 시각 목록(모든 회차의 제출 + 복습 기록, 오래된 순)."""
    with open_session() as session:
        reviews = session.execute(
            select(
                Review.platform,
                Review.problem_reference,
                Review.problem_id,
                Review.title,
                Review.tier_name,
                Review.created_at,
            ).order_by(Review.created_at.asc())
        ).mappings()
        problems: dict[tuple[str, str], dict] = {}
        for review in reviews:
            row = dict(review)
            created_at = row.pop("created_at")
            key = (row["platform"], row["problem_reference"])
            # 제목과 난이도는 마지막 회차의 값이다.
            times = problems[key]["study_times"] if key in problems else []
            problems[key] = {**row, "study_times": [*times, created_at]}
        repeats = session.execute(select(ProblemMark.platform, ProblemMark.problem_reference, ProblemMark.repeated_at))
        for platform, problem_reference, repeated_at in repeats:
            problem = problems.get((platform, problem_reference))
            if problem is not None:
                problem["study_times"] = sorted(problem["study_times"] + json.loads(repeated_at))
    return list(problems.values())
