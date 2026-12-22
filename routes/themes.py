from fastapi import APIRouter, HTTPException, Query, Response

import themes as theme_service
from routes.request_validation import require_platform

router = APIRouter()


@router.get("/api/themes", response_model=None)
def get_themes(response: Response, platform: str = "codeforces") -> dict[str, list[dict]]:
    # 테마 목록은 정적이라 브라우저 캐시를 허용한다(플랫폼이 쿼리에 있어 URL 별로 갈린다).
    response.headers["Cache-Control"] = "public, max-age=3600"
    platform = require_platform(platform or "codeforces")
    return {"themes": theme_service.list_themes(platform)}


@router.get("/api/themes/problems", response_model=None)
def get_theme_problems(
    response: Response,
    platform: str = "codeforces",
    themes: str = "",
    min_level: int | None = Query(None, alias="min"),
    max_level: int | None = Query(None, alias="max"),
) -> dict:
    """themes 는 쉼표로 구분한 테마 id. min·max 를 생략하면 플랫폼 기본 범위다."""
    # 푼 문제 제외 결과라 사용자 상태에 의존 — 브라우저 캐시 금지(클라이언트 캐싱은 localStorage 계층이 담당).
    response.headers["Cache-Control"] = "no-store"
    # `?platform=` (빈 값) 은 normalize_platform 이 "boj" 로 채운다 — 이 엔드포인트의
    # 기본값은 codeforces 이므로 먼저 채우고 검증한다(recommend.py 와 같은 이유).
    platform = require_platform(platform or "codeforces")
    theme_ids = list(dict.fromkeys(theme_id.strip() for theme_id in themes.split(",") if theme_id.strip()))
    if not theme_ids:
        raise HTTPException(status_code=400, detail="테마를 하나 이상 선택해주세요.")
    try:
        low, high = theme_service.resolve_range(platform, min_level, max_level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    selected = []
    for theme_id in theme_ids:
        theme = theme_service.find_theme(theme_id)
        if theme is None or not theme_service.is_theme_supported(platform, theme):
            raise HTTPException(status_code=404, detail="존재하지 않는 테마입니다.")
        selected.append(theme)
    return theme_service.build_theme_response(platform, selected, low, high)
