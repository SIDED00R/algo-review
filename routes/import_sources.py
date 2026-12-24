"""자동 가져오기 — 등록한 계정의 새 기록을 하루 한 번 가져온다.

예약 실행이 아니라 화면을 열 때 부른다. 마지막 시도에서 하루가 지나지 않은 계정은 건너뛴다.
"""

import logging
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, HTTPException

import db
from definitions.platforms import build_unsupported_platform_error
from routes.api_schemas import CodeforcesImportRequest, GithubImportRequest, LeetcodeImportRequest
from routes.import_codeforces import import_codeforces_history
from routes.import_github import import_from_github
from routes.import_leetcode import import_leetcode_history
from routes.request_validation import require_platform

router = APIRouter()
logger = logging.getLogger("uvicorn.error")

_IMPORT_INTERVAL = timedelta(days=1)


@router.get("/api/import-sources", response_model=None)
def list_import_sources() -> dict[str, list[dict]]:
    return {"sources": db.get_import_sources()}


@router.delete("/api/import-sources/{platform}", response_model=None)
def delete_import_source(platform: str) -> dict[str, bool]:
    db.delete_import_source(require_platform(platform))
    return {"ok": True}


@router.post("/api/import-sources/run", response_model=None)
def run_due_imports() -> dict[str, list[dict]]:
    """하루가 지난 계정만 가져온다. 하나가 실패해도 나머지는 이어서 하고, 실패 이유는 계정에 남긴다."""
    attempted_before = (datetime.now(UTC) - _IMPORT_INTERVAL).isoformat()
    results = []
    for source in db.get_import_sources():
        platform = source["platform"]
        claimed = db.claim_import_source(platform, attempted_before)
        if claimed is None:
            continue
        error = ""
        imported_count = 0
        try:
            outcome = _import_new_solutions(platform, claimed["account"], claimed["import_count"])
        except HTTPException as e:
            error = str(e.detail)
        except Exception as e:  # noqa: BLE001 항목별 처리(다음 계정은 이어서 가져온다)
            # 키를 실은 호출 경로다 — 예외 원문을 남기지 않고 타입명만 남긴다.
            logger.warning("자동 가져오기 실패 (%s): %s", platform, type(e).__name__)
            error = f"가져오기 실패 ({type(e).__name__})"
        else:
            imported_count = outcome["imported_count"]
            # 백준만 일부 실패를 돌려준다. 저장하지 못한 문제는 다음 자동 가져오기가 다시 시도한다.
            if outcome.get("failed"):
                error = f"{len(outcome['failed'])}개 문제를 가져오지 못했습니다."
        db.set_import_source_error(platform, error)
        results.append({"platform": platform, "imported_count": imported_count, "error": error})
    return {"results": results}


def _import_new_solutions(platform: str, account: str, count: int) -> dict:
    """직접 가져오기와 같은 일을 한다. 키·세션은 서버에 설정된 것만 쓴다."""
    if platform == "codeforces":
        return import_codeforces_history(CodeforcesImportRequest(handle=account, count=count))
    if platform == "leetcode":
        return import_leetcode_history(LeetcodeImportRequest(username=account, count=count))
    if platform == "boj":
        # 비공개 저장소는 연결된 GitHub 계정의 토큰이 있어야 읽힌다.
        github_settings = db.get_github_settings()
        token = github_settings["access_token"] if github_settings else None
        return import_from_github(GithubImportRequest(repository=account, token=token))
    raise build_unsupported_platform_error(platform)
