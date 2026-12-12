import problem_pool
import themes as theme_service
from fastapi import APIRouter, HTTPException, Query, Response
from routes.helpers import require_platform
from demo_mode import IS_DEMO, DEMO_THEME_LIST, DEMO_THEME_PROBLEMS

router = APIRouter()


@router.get("/api/themes")
def get_themes(response: Response, platform: str = "codeforces"):
    # 테마 목록은 정적이라 브라우저 캐시를 허용한다(플랫폼이 쿼리에 있어 URL 별로 갈린다).
    response.headers["Cache-Control"] = "public, max-age=3600"
    platform = require_platform(platform or "codeforces")
    themes = DEMO_THEME_LIST if IS_DEMO else theme_service.get_theme_list(platform)
    return {"themes": themes}


@router.get("/api/themes/problems")
def get_theme_problems(response: Response, platform: str = "codeforces", themes: str = "",
                       min_level: int | None = Query(None, alias="min"),
                       max_level: int | None = Query(None, alias="max")):
    """themes 는 쉼표로 구분한 테마 id. min·max 를 생략하면 플랫폼 기본 범위다."""
    # 푼 문제 제외 결과라 사용자 상태에 의존 — 브라우저 캐시 금지(클라이언트 캐싱은 localStorage 계층이 담당).
    response.headers["Cache-Control"] = "no-store"
    # `?platform=` (빈 값) 은 normalize_platform 이 "boj" 로 채운다 — 이 엔드포인트의
    # 기본값은 codeforces 이므로 먼저 채우고 검증한다(recommend.py 와 같은 이유).
    platform = require_platform(platform or "codeforces")
    theme_ids = list(dict.fromkeys(t.strip() for t in themes.split(",") if t.strip()))
    if not theme_ids:
        raise HTTPException(status_code=400, detail="테마를 하나 이상 선택해주세요.")
    try:
        lo, hi = theme_service.resolve_range(platform, min_level, max_level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if IS_DEMO:
        return _demo_theme_problems(platform, theme_ids, lo, hi)

    selected = []
    for theme_id in theme_ids:
        theme = theme_service.find_theme(theme_id)
        if theme is None or not theme_service.theme_supports(platform, theme):
            raise HTTPException(status_code=404, detail="존재하지 않는 테마입니다.")
        selected.append(theme)
    return theme_service.build_theme_response(platform, selected, lo, hi)


def _demo_theme_problems(platform: str, theme_ids: list[str], lo: int, hi: int) -> dict:
    """데모 데이터로 같은 모양의 응답을 만든다. 데모에는 푼 문제 기록이 없다."""
    labels, pools = [], []
    for theme_id in theme_ids:
        data = DEMO_THEME_PROBLEMS.get((platform, theme_id))
        if data is None:
            raise HTTPException(status_code=404, detail="존재하지 않는 테마입니다.")
        labels.append(data["theme"])
        pools.append((theme_id, problem_pool.filter_range(platform, data["problems"], lo, hi)))
    return {
        "platform": platform,
        "themes": labels,
        "range": {"min": lo, "max": hi},
        "problems": theme_service.merge_theme_problems(platform, pools, set()),
    }
