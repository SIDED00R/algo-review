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
    skipped_count = len(problems) - len(new_problems)
    imported_count, failed = 0, []

    if new_problems:
        imported_count, failed = _import_problems(repository, request.token, new_problems)
    if request.is_automatic:
        db.save_import_source("boj", repository)

    return {
        "found_count": len(problems),
        "imported_count": imported_count,
        "skipped_count": skipped_count,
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
            # 401 로 내면 로그인 게이트의 '로그인 필요'(login_gate.py)와 섞이므로 400 으로 낸다.
            raise HTTPException(status_code=400, detail="GitHub 토큰이 유효하지 않습니다.") from e
        raise build_upstream_failure("GitHub API 오류", e) from e
    except requests.RequestException as e:
        # JSON 이 아닌 응답의 JSONDecodeError 는 ValueError 이기도 해서 아래 400 보다 먼저 거른다.
        raise build_upstream_failure("GitHub API 오류", e) from e
    except ValueError as e:
        # clients.github 가 만든 안내(잘린 트리, 헤더에 넣을 수 없는 토큰)는 요청자가 고칠 수 있어 그대로 보여준다.
        raise HTTPException(status_code=400, detail=str(e)) from e
    except Exception as e:
        raise build_upstream_failure("GitHub API 오류", e) from e


def _import_problems(repository: str, token: str | None, new_problems: list[dict]) -> tuple[int, list[int]]:
    """새 문제의 메타와 코드를 받아 저장한다.

    Returns:
        (저장한 수, 실패한 문제 번호 목록).
    """
    imported_count, failed = 0, []
    new_ids = [problem["problem_id"] for problem in new_problems]
    information_by_id = api_client.get_boj_problems_bulk(new_ids)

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
        imported_count += 1
    return imported_count, failed
