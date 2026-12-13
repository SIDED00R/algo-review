import logging

from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from clients import UpstreamUnavailableError
from config import settings
from routes.api_schemas import LeetcodeImportRequest
from routes.repository_upload import build_readme, build_solution_target, merged_github_target, push_solution

logger = logging.getLogger("uvicorn.error")
router = APIRouter()


@router.post("/api/import-leetcode")
def import_leetcode_history(req: LeetcodeImportRequest):
    # 세션 쿠키가 있으면 내 AC 제출 코드까지, 없으면 공개 API 의 최근 AC 목록만(코드 없음).
    session = (req.session or settings.leetcode_session or "").strip() or None
    submissions = _fetch_leetcode_history(req.username, req.count, session)

    existing_keys = db.get_solved_problem_keys()
    new_subs = [s for s in submissions if ("leetcode", s["problem_reference"]) not in existing_keys]
    skipped = len(submissions) - len(new_subs)

    github_repository, github_token = merged_github_target(req.github_repository or "", req.github_token or "")
    github_pushed = _save_and_push_submissions(new_subs, github_repository, github_token)

    return {
        "username": req.username,
        "total_found": len(submissions),
        "imported": len(new_subs),
        "skipped": skipped,
        "has_source": any(bool(s.get("code")) for s in submissions),
        "github_pushed": github_pushed,
        "github_repository": github_repository or "",
    }


def _fetch_leetcode_history(username: str, count: int, session: str | None) -> list[dict]:
    """AC 제출 목록. 실패는 HTTPException 으로 바꾼다."""
    try:
        return api_client.get_leetcode_user_submissions(username, count=count, session=session)
    except UpstreamUnavailableError as e:
        # 상류 장애다 — 400 으로 주면 사용자가 자기 입력을 고치려 한다.
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValueError as e:
        # ValueError 는 clients.leetcode 가 직접 만든 안전한 메시지만 담는다.
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        # 쿠키를 실은 호출 경로다 — 예외 원문을 노출하지 않고 타입명만 노출한다.
        logger.exception("LeetCode 기록 조회 실패")
        raise HTTPException(status_code=502, detail=f"LeetCode 기록 조회 실패 ({type(e).__name__})") from None


def _save_and_push_submissions(new_subs: list[dict], github_repository: str, github_token: str) -> int:
    """새 제출을 저장하고, 저장소가 연결돼 있으면 코드가 있는 제출을 push 한다. push 성공 수를 돌려준다."""
    github_push_enabled = bool(github_repository and github_token)
    github_pushed = 0

    for sub in new_subs:
        db.save_solved_problem(
            problem_id=sub["problem_id"],
            title=sub["title"],
            tier=sub["tier"],
            tier_name=sub["tier_name"],
            tags=sub["tags"],
            code=sub["code"],
            language=sub["language"],
            platform="leetcode",
            problem_reference=sub["problem_reference"],
        )
        if github_push_enabled and sub.get("code"):
            ext = api_client.get_file_extension(sub["language"])
            ref = sub["problem_reference"]
            folder, msg = build_solution_target("leetcode", ref, sub["title"], sub["tier_name"])
            readme = build_readme(ref, sub["title"], sub["tier_name"], sub["tags"], sub["language"], sub["problem_url"])
            if push_solution(github_repository, github_token, folder, ref, ext, sub["code"], readme, msg):
                github_pushed += 1
    return github_pushed
