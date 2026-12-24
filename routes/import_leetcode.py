import logging

from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from clients import UpstreamUnavailableError
from config import settings
from routes.api_schemas import LeetcodeImportRequest
from routes.repository_upload import build_solution_target, merge_github_target, push_solution
from services.solution_readme import build_readme

logger = logging.getLogger("uvicorn.error")
router = APIRouter()


@router.post("/api/import-leetcode", response_model=None)
def import_leetcode_history(request: LeetcodeImportRequest) -> dict:
    # 세션 쿠키가 있으면 내 AC 제출 코드까지, 없으면 공개 API 의 최근 AC 목록만(코드 없음).
    session = (request.session or settings.leetcode_session or "").strip() or None
    submissions = _fetch_leetcode_history(request.username, request.count, session)

    existing_keys = db.get_solved_problem_keys()
    new_submissions = [
        submission for submission in submissions if ("leetcode", submission["problem_reference"]) not in existing_keys
    ]
    skipped_count = len(submissions) - len(new_submissions)

    github_repository, github_token = merge_github_target(request.github_repository or "", request.github_token or "")
    db.fill_missing_solved_values("leetcode", submissions)
    github_pushed_count = _save_and_push_submissions(new_submissions, github_repository, github_token)
    if request.is_automatic:
        db.save_import_source("leetcode", request.username, request.count)

    return {
        "username": request.username,
        "found_count": len(submissions),
        "imported_count": len(new_submissions),
        "skipped_count": skipped_count,
        "has_source": any(bool(submission.get("code")) for submission in submissions),
        "github_pushed_count": github_pushed_count,
        "github_repository": github_repository or "",
    }


def _fetch_leetcode_history(username: str, count: int, session: str | None) -> list[dict]:
    """AC 제출 목록. 실패는 HTTPException 으로 바꾼다."""
    try:
        return api_client.get_leetcode_user_submissions(username, count=count, session=session)
    except UpstreamUnavailableError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValueError as e:
        # ValueError 는 clients.leetcode 가 직접 만든 안전한 메시지만 담는다.
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        # 쿠키를 실은 호출 경로다 — 예외 원문을 노출하지 않고 타입명만 노출한다.
        logger.exception("LeetCode 기록 조회 실패")
        raise HTTPException(status_code=502, detail=f"LeetCode 기록 조회 실패 ({type(e).__name__})") from e


def _save_and_push_submissions(new_submissions: list[dict], github_repository: str, github_token: str) -> int:
    """새 제출을 저장하고, 저장소가 연결돼 있으면 코드가 있는 제출을 push 한다. push 성공 수를 돌려준다."""
    github_push_enabled = bool(github_repository and github_token)
    github_pushed_count = 0

    for submission in new_submissions:
        db.save_solved_problem(
            problem_id=submission["problem_id"],
            title=submission["title"],
            tier=submission["tier"],
            tier_name=submission["tier_name"],
            tags=submission["tags"],
            code=submission["code"],
            language=submission["language"],
            platform="leetcode",
            problem_reference=submission["problem_reference"],
            solved_at=submission["solved_at"],
        )
        if github_push_enabled and submission.get("code"):
            extension = api_client.get_file_extension(submission["language"])
            reference = submission["problem_reference"]
            folder, message = build_solution_target("leetcode", reference, submission["title"], submission["tier_name"])
            readme = build_readme(
                reference,
                submission["title"],
                submission["tier_name"],
                submission["tags"],
                submission["language"],
                submission["problem_url"],
                submitted_at=submission["solved_at"],
            )
            if push_solution(
                github_repository, github_token, folder, reference, extension, submission["code"], readme, message
            ):
                github_pushed_count += 1
    return github_pushed_count
