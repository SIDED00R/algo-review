import logging
import time

from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from clients import UpstreamUnavailableError
from config import settings
from routes.api_schemas import CodeforcesImportRequest
from routes.repository_upload import merge_github_target, save_and_push_submissions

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
    github_pushed_count = save_and_push_submissions("codeforces", new_submissions, github_repository, github_token)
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
