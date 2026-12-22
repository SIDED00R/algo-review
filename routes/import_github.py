import logging

import requests
from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from routes.api_schemas import GithubImportRequest
from routes.upstream_failures import build_upstream_failure

router = APIRouter()
logger = logging.getLogger("uvicorn.error")


@router.post("/api/import-github", response_model=None)
def import_from_github(request: GithubImportRequest) -> dict:
    repository = request.repository
    problems = _fetch_baekjoonhub_problems(repository, request.token)

    if not problems:
        raise HTTPException(
            status_code=404, detail="백준 풀이 파일을 찾을 수 없습니다. BaekjoonHub 저장소가 맞는지 확인하세요."
        )

    existing_ids = db.get_solved_problem_ids()
    new_problems = [problem for problem in problems if problem["problem_id"] not in existing_ids]
    skipped = len(problems) - len(new_problems)
    imported, failed = 0, []

    if new_problems:
        imported, failed = _import_problems(repository, request.token, new_problems)
    if request.is_automatic:
        db.save_import_source("boj", repository)

    return {
        "total_found": len(problems),
        "imported": imported,
        "skipped": skipped,
        "failed": failed,
    }


def _fetch_baekjoonhub_problems(repository: str, token: str | None) -> list[dict]:
    """저장소의 BaekjoonHub 풀이 목록. 실패는 HTTPException 으로 바꾼다."""
    try:
        return api_client.get_baekjoonhub_problems(repository, token)
    except requests.exceptions.HTTPError as e:
        status = e.response.status_code if e.response is not None else 502
        if status == 404:
            raise HTTPException(
                status_code=404, detail="저장소를 찾을 수 없습니다. owner/repo 형식과 철자를 확인하세요."
            ) from e
        if status == 401:
            # 400 이다 — 이 API 자체에는 인증 체계가 없고 WWW-Authenticate 도 없다.
            # 거절된 것은 요청 본문에 담겨 온 GitHub 토큰이므로 요청자 입력 오류다.
            raise HTTPException(status_code=400, detail="GitHub 토큰이 유효하지 않습니다.") from e
        raise HTTPException(status_code=502, detail=f"GitHub API 오류 ({type(e).__name__})") from None
    except ValueError as e:
        # clients.github 가 만든 사용자용 안내는 그대로 보여준다 — 상류 장애가 아니라
        # 요청 대상의 한도 초과라 대처법이 다르다.
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise build_upstream_failure("GitHub API 오류", e) from e


def _import_problems(repository: str, token: str | None, new_problems: list[dict]) -> tuple[int, list[int]]:
    """새 문제의 메타와 코드를 받아 저장한다. (저장한 수, 실패한 문제 번호 목록)."""
    imported, failed = 0, []
    new_ids = [problem["problem_id"] for problem in new_problems]
    information_by_id = api_client.get_problems_bulk(new_ids)

    for problem in new_problems:
        problem_id = problem["problem_id"]
        information = information_by_id.get(problem_id)
        if not information:
            failed.append(problem_id)
            continue

        try:
            code = api_client.get_raw_github_content(repository, problem["path"], token)
        except Exception as e:  # noqa: BLE001 항목별 처리
            logger.warning("파일 내용 다운로드 실패 (problem_id=%s, path=%s): %s", problem_id, problem["path"], e)
            failed.append(problem_id)
            continue

        db.save_solved_problem(
            problem_id=problem_id,
            title=information["title"],
            tier=information["tier"],
            tier_name=information["tier_name"],
            tags=information["tags"],
            code=code,
            language=problem.get("language", ""),
            platform="boj",
            problem_reference=str(problem_id),
        )
        imported += 1
    return imported, failed
