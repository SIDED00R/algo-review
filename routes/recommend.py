from fastapi import APIRouter, HTTPException, Query

import problem_pool
import recommender
from clients import ProblemSearchError
from routes.average_difficulty import get_average_difficulty
from routes.request_validation import build_unsupported_platform_response, require_platform

router = APIRouter()


@router.get("/api/recommend", response_model=None)
def get_recommendations(
    platform: str = Query("codeforces"),
    exclude: str = Query(""),
    min_level: int | None = Query(None, alias="min"),
    max_level: int | None = Query(None, alias="max"),
) -> dict:
    """min·max 를 생략하면 평균 난이도로 범위를 자동으로 정한다."""
    # 기본값이 codeforces 라 빈 값만 먼저 채우고 검증은 공용 헬퍼에 맡긴다 —
    # 검증 진입점이 갈리면 케이스 정규화·오류 문구가 라우터마다 달라진다.
    platform = require_platform(platform or "codeforces")
    try:
        problem_pool.check_level_range(platform, min_level, max_level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    extra_exclude = _parse_excludes(platform, exclude)

    try:
        average, has_average, tier_name = get_average_difficulty(platform)
    except ValueError as e:
        # get_average_difficulty 는 미지원 플랫폼에만 ValueError 를 낸다.
        raise HTTPException(status_code=400, detail=str(e)) from e

    # 응답에 싣는 평균. 추천 범위는 원래 평균값(BOJ 평균 티어 / CF 평균 레이팅)으로 계산한다 —
    # 기록이 없으면 평균은 추천용 기본값이라 화면에는 0 으로 낸다. CF 는 tier_name(CF 1200)으로만 보인다.
    display_average_tier = 0 if platform == "codeforces" or not has_average else average
    band = recommender.build_bands(platform, average, min_level, max_level)

    # 키 집합을 분기마다 같게 유지한다 — 다르면 프론트가 방어 코드로 메꾸게 되고,
    # 나중에 키 하나를 지워도 아무 데서도 드러나지 않는다.
    # empty_reason: 추천이 빈 이유 — no_history(태그 달린 기록 없음) / no_match(범위 안에 안 푼 문제 없음).
    # 검색 실패는 error 에 싣는다(themes 응답과 같은 계약).
    response = {
        "average_tier": display_average_tier,
        "tier_name": tier_name,
        "tier_range": recommender.describe_range(platform, band),
        "range": {"min": band[0], "max": band[3]},
        "weak_tags": [],
        "recommendations": [],
        "platform": platform,
        "error": "",
        "empty_reason": "",
    }
    return _fill_recommendations(response, platform, band, extra_exclude, average)


def _parse_excludes(platform: str, exclude: str) -> set:
    """`?exclude=` 쉼표 목록을 저장된 식별자 형식으로 맞춘 집합."""
    extra_exclude: set = set()
    if exclude:
        for raw in exclude.split(","):
            raw = raw.strip()
            if not raw:
                continue
            if platform == "boj":
                try:
                    extra_exclude.add(int(raw))
                except ValueError:
                    continue  # BOJ 번호가 아닌 값은 제외할 문제가 없다
            elif platform == "codeforces":
                # 저장 시 normalize_codeforces_problem_reference 가 대문자화하므로 여기서도 맞춘다 —
                # `?exclude=4a` 가 저장된 `4A` 와 매칭되지 않으면 제외가 조용히 무효가 된다.
                extra_exclude.add(raw.upper())
            elif platform == "leetcode":
                # 저장된 problem_reference 는 소문자 slug 다.
                extra_exclude.add(raw.lower())
            else:
                raise build_unsupported_platform_response(platform)
    return extra_exclude


def _fill_recommendations(response: dict, platform: str, band, extra_exclude: set, average: float) -> dict:
    """약한 태그로 추천을 찾아 response 의 weak_tags·recommendations·error·empty_reason 을 채운다."""
    candidates = recommender.find_weak_core_tags(platform, average)
    if not candidates:
        response["empty_reason"] = "no_history"
        return response
    try:
        recommendations = recommender.get_recommendations(candidates, platform, band, extra_exclude, average=average)
    except ProblemSearchError as e:
        response["weak_tags"] = [candidate["tag"] for candidate in candidates[: recommender.WANTED_TAG_COUNT]]
        response["error"] = str(e)
        return response
    response["recommendations"] = recommendations
    response["weak_tags"] = [recommendation["tag"] for recommendation in recommendations]
    if not recommendations:
        response["empty_reason"] = "no_match"
    return response
