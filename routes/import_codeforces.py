import logging
import time

from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from clients import UpstreamUnavailableError
from config import settings
from routes.api_schemas import CodeforcesImportRequest
from routes.repository_upload import build_solution_target, merge_github_target, push_solution
from services.solution_readme import build_readme

logger = logging.getLogger("uvicorn.error")
router = APIRouter()

# CF API 는 2초에 1회를 넘기면 429 를 준다 — 여유를 두고 쉰다.
_CODEFORCES_RATE_LIMIT_SECONDS = 2.1


@router.post("/api/import-codeforces", response_model=None)
def import_codeforces_history(request: CodeforcesImportRequest) -> dict:
    handle = request.handle

    api_key = (request.api_key or settings.codeforces_api_key or "").strip() or None
    api_secret = (request.api_secret or settings.codeforces_api_secret or "").strip() or None
    if bool(api_key) != bool(api_secret):
        raise HTTPException(status_code=400, detail="Codeforces API Key와 Secret은 둘 다 입력하거나 둘 다 비워두세요.")

    user, submissions = _fetch_codeforces_history(handle, request.count, api_key, api_secret)

    existing_keys = db.get_solved_problem_keys()
    new_submissions = [
        submission for submission in submissions if ("codeforces", submission["problem_reference"]) not in existing_keys
    ]
    skipped_count = len(submissions) - len(new_submissions)

    github_repository, github_token = merge_github_target(request.github_repository or "", request.github_token or "")
    db.fill_missing_solved_values("codeforces", submissions)
    github_pushed_count = _save_and_push_submissions(new_submissions, github_repository, github_token)
    if request.is_automatic:
        db.save_import_source("codeforces", handle, request.count)

    return {
        "handle": user.get("handle", handle),
        "found_count": len(submissions),
        "imported_count": len(new_submissions),
        "skipped_count": skipped_count,
        "has_source": any(bool(submission.get("code")) for submission in submissions),
        "github_pushed_count": github_pushed_count,
        "github_repository": github_repository or "",
    }


def _fetch_codeforces_history(
    handle: str, count: int, api_key: str | None, api_secret: str | None
) -> tuple[dict, list[dict]]:
    """사용자 정보와 제출 목록을 조회한다. 실패는 HTTPException 으로 바꾼다."""
    try:
        user = api_client.get_codeforces_user_information(handle)
        time.sleep(_CODEFORCES_RATE_LIMIT_SECONDS)
        submissions = api_client.get_codeforces_user_submissions(
            handle,
            count=count,
            api_key=api_key,
            api_secret=api_secret,
        )
    except UpstreamUnavailableError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except ValueError as e:
        # ValueError 문구에는 키가 실리지 않는다(Codeforces 가 준 안내이거나 clients.codeforces 가 만든 문구다).
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        # 예외 원문을 응답에 싣지 않고 타입명만 보낸다.
        logger.exception("Codeforces 기록 조회 실패")
        raise HTTPException(status_code=502, detail=f"Codeforces 기록 조회 실패 ({type(e).__name__})") from e
    return user, submissions


def _save_and_push_submissions(new_submissions: list[dict], github_repository: str, github_token: str) -> int:
    """새 제출을 저장하고, 저장소가 연결돼 있으면 코드가 있는 제출을 push 한다. push 성공 수를 돌려준다."""
    github_push_enabled = bool(github_repository and github_token)
    github_pushed_count = 0

    for submission in new_submissions:
        db.save_solved_problem(
            problem_id=0,
            title=submission["title"],
            tier=0,
            tier_name=submission["tier_name"],
            tags=submission["tags"],
            code=submission["code"],
            language=submission["language"],
            platform="codeforces",
            problem_reference=submission["problem_reference"],
            solved_at=submission["solved_at"],
        )
        if github_push_enabled and submission.get("code"):
            # get_codeforces_user_submissions 가 아래 키를 전부 채운다 — 계약을 믿고 직접 인덱싱한다.
            extension = api_client.get_file_extension(submission["language"])
            reference = submission["problem_reference"]
            folder, message = build_solution_target("codeforces", reference, submission["title"])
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
