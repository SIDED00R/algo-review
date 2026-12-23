"""언어별 풀이 — 리뷰한 문제를 다른 언어로 다시 푼 풀이를 언어마다 하나씩 저장하고 저장소에 올린다."""

from fastapi import APIRouter, HTTPException

import clients as api_client
import db
from definitions.programming_languages import RUN_LANGUAGES
from routes.api_schemas import LanguageSolutionSaveRequest
from routes.repository_upload import build_solution_target, require_github_target
from routes.request_validation import require_platform, require_problem_reference

router = APIRouter()

# 실행 언어 값 → 리뷰 언어 값. 리뷰 언어 값이 저장소 파일 확장자를 정한다.
# SQL 은 SQL 문제에서만 고르는 언어라 다시 풀 언어가 아니다.
_REVIEW_LANGUAGE_BY_SOLUTION_LANGUAGE = {
    value: review_language for value, _label, _mode, review_language, sql_only in RUN_LANGUAGES if not sql_only
}


def _require_solution_language(language: str) -> str:
    if language not in _REVIEW_LANGUAGE_BY_SOLUTION_LANGUAGE:
        raise HTTPException(status_code=400, detail="다시 풀 수 있는 언어가 아닙니다.")
    return language


def _find_run_language(review_language: str) -> str:
    """리뷰 언어와 저장소 파일 확장자가 같은 실행 언어 값. 없으면 빈 문자열이다."""
    extension = api_client.get_file_extension(review_language)
    return next(
        (
            value
            for value, _label, _mode, language, _sql in RUN_LANGUAGES
            if api_client.get_file_extension(language) == extension
        ),
        "",
    )


@router.get("/api/language-solutions/{platform}/{problem_reference}", response_model=None)
def list_language_solutions(platform: str, problem_reference: str) -> dict:
    platform = require_platform(platform)
    problem_reference = require_problem_reference(platform, problem_reference)
    reviews = db.get_reviews_by_problem(platform, problem_reference)
    original_language = reviews[0]["language"] if reviews else ""
    return {
        "original_language": original_language,
        # 이 언어의 풀이는 올리지 않는다 — 리뷰한 코드와 같은 파일이다. 화면은 이 언어를 고를 수 없게 한다.
        "original_run_language": _find_run_language(original_language) if reviews else "",
        "solutions": db.get_language_solutions(platform, problem_reference),
    }


@router.post("/api/language-solutions/{platform}/{problem_reference}", response_model=None)
def save_language_solution(
    platform: str, problem_reference: str, request: LanguageSolutionSaveRequest
) -> dict[str, str]:
    platform = require_platform(platform)
    problem_reference = require_problem_reference(platform, problem_reference)
    language = _require_solution_language(request.language)
    # 빈 코드로 덮으면 저장해 둔 풀이가 사라진다.
    if not request.code.strip():
        raise HTTPException(status_code=400, detail="저장할 코드가 없습니다.")
    updated_at = db.save_language_solution(platform, problem_reference, language, request.code)
    return {"language": language, "updated_at": updated_at}


@router.post("/api/language-solutions/{platform}/{problem_reference}/{language}/push", response_model=None)
def push_language_solution(platform: str, problem_reference: str, language: str) -> dict:
    """저장한 풀이의 코드 파일 하나를 리뷰 업로드와 같은 규칙의 문제 폴더에 커밋한다(없으면 새로 생긴다).

    README 는 만들지도 덮지도 않는다.
    """
    platform = require_platform(platform)
    problem_reference = require_problem_reference(platform, problem_reference)
    language = _require_solution_language(language)
    github_repository, github_token = require_github_target()

    solution = db.get_language_solution(platform, problem_reference, language)
    if solution is None:
        raise HTTPException(status_code=404, detail="저장한 풀이가 없습니다. 먼저 풀이를 저장해주세요.")
    reviews = db.get_reviews_by_problem(platform, problem_reference)
    if not reviews:
        raise HTTPException(status_code=404, detail="리뷰 기록이 없는 문제라 올릴 폴더를 정할 수 없습니다.")
    latest = reviews[0]
    review_language = _REVIEW_LANGUAGE_BY_SOLUTION_LANGUAGE[language]
    extension = api_client.get_file_extension(review_language)
    # 회차마다 올린 리뷰 코드 파일이 저장소에 남는다(커밋은 파일을 지우지 않는다) — 옛 회차와 겹쳐도 덮는다.
    same_file_review = next(
        (review for review in reviews if api_client.get_file_extension(review["language"]) == extension), None
    )
    if same_file_review is not None:
        raise HTTPException(
            status_code=409,
            detail=f"리뷰한 풀이({same_file_review['language']})와 같은 {extension} 파일이라 올리면 리뷰한 코드를 덮습니다.",
        )

    # 폴더는 리뷰 업로드와 같다 — 최신 회차의 제목·난이도로 짓는다(재리뷰의 재업로드와 같은 기준).
    folder, message = build_solution_target(platform, problem_reference, latest["title"], latest["tier_name"])
    path = f"{folder}/{problem_reference}{extension}"
    files = [{"path": path, "content": solution["code"]}]
    if not api_client.push_files_to_github(github_repository, github_token, files, f"{message} ({review_language})"):
        raise HTTPException(status_code=502, detail="GitHub push에 실패했습니다.")
    return {"pushed": True, "repository": github_repository, "path": path}
