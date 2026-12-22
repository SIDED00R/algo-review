from fastapi import APIRouter, HTTPException, Query

import db
import problem_pool
import recommender
from clients import ProblemSearchError
from routes.api_schemas import RecommendationFeedbackRequest
from routes.average_difficulty import get_average_difficulty
from routes.request_validation import (
    build_unsupported_platform_response,
    require_platform,
    require_problem_reference,
)

router = APIRouter()


@router.get("/api/recommend", response_model=None)
def get_recommendations(
    platform: str = Query("codeforces"),
    exclude: str = Query(""),
    tag: str = Query(""),
    min_level: int | None = Query(None, alias="min"),
    max_level: int | None = Query(None, alias="max"),
) -> dict:
    """min·max 를 생략하면 평균 난이도와 난이도 반응으로 범위를, tag 를 생략하면 약한 순서로 분야를 자동으로 정한다."""
    # 기본값이 codeforces 라 빈 값만 먼저 채우고 검증은 공용 헬퍼에 맡긴다 —
    # 검증 진입점이 갈리면 케이스 정규화·오류 문구가 라우터마다 달라진다.
    platform = require_platform(platform or "codeforces")
    try:
        problem_pool.check_level_range(platform, min_level, max_level)
        average, has_average, tier_name = get_average_difficulty(platform)
        candidates = _find_candidates(platform, average, tag)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    feedbacks = db.get_recommendation_feedback(platform)
    level_shift = recommender.count_level_shift(platform, feedbacks)
    extra_exclude = _convert_references(
        platform, exclude.split(",") + [feedback["problem_reference"] for feedback in feedbacks]
    )

    # 응답에 싣는 평균. 추천 범위는 원래 평균값(BOJ 평균 티어 / CF 평균 레이팅)으로 계산한다 —
    # 기록이 없으면 평균은 추천용 기본값이라 화면에는 0 으로 낸다. CF 는 tier_name(CF 1200)으로만 보인다.
    display_average_tier = 0 if platform == "codeforces" or not has_average else average
    shifted_average = recommender.shift_average(platform, average, level_shift)
    band = recommender.build_bands(platform, shifted_average, min_level, max_level)

    # 키 집합을 분기마다 같게 유지한다 — 다르면 프론트가 방어 코드로 메꾸게 되고,
    # 나중에 키 하나를 지워도 아무 데서도 드러나지 않는다.
    # empty_reason: 추천이 빈 이유 — no_history(태그 달린 기록 없음) / no_match(범위 안에 안 푼 문제 없음).
    # 검색 실패는 error 에 싣는다(themes 응답과 같은 계약).
    response = {
        "average_tier": display_average_tier,
        "tier_name": tier_name,
        "tier_range": recommender.describe_range(platform, band),
        "range": {"min": band[0], "max": band[3]},
        "feedback": {"count": len(feedbacks), "level_shift": level_shift},
        "weak_tags": [],
        "recommendations": [],
        "platform": platform,
        "error": "",
        "empty_reason": "",
    }
    return _fill_recommendations(response, platform, band, extra_exclude, average, candidates, bool(tag))


def _find_candidates(platform: str, average: float, tag: str) -> list[dict]:
    if tag:
        return [recommender.build_chosen_tag_candidate(platform, average, tag)]
    return recommender.find_weak_core_tags(platform, average)


def _convert_references(platform: str, references: list[str]) -> set:
    """문제 번호들을 문제 풀의 식별자 형식으로 맞춘 집합. 빈 값과 형식이 틀린 값은 버린다."""
    values = [reference.strip() for reference in references if reference.strip()]
    if platform == "boj":
        return {int(value) for value in values if value.isdecimal()}
    if platform == "codeforces":
        # 저장 시 normalize_codeforces_problem_reference 가 대문자화하므로 여기서도 맞춘다 —
        # `?exclude=4a` 가 저장된 `4A` 와 매칭되지 않으면 제외가 조용히 무효가 된다.
        return {value.upper() for value in values}
    if platform == "leetcode":
        # 저장된 problem_reference 는 소문자 slug 다.
        return {value.lower() for value in values}
    raise build_unsupported_platform_response(platform)


def _fill_recommendations(
    response: dict, platform: str, band, extra_exclude: set, average: float, candidates: list[dict], is_chosen_tag: bool
) -> dict:
    """후보 태그로 추천을 찾아 response 의 weak_tags·recommendations·error·empty_reason 을 채운다."""
    if not candidates:
        response["empty_reason"] = "no_history"
        return response
    try:
        recommendations = recommender.get_recommendations(
            candidates,
            platform,
            band,
            extra_exclude,
            average=average,
            tag_share=recommender.WANTED_TAG_COUNT if is_chosen_tag else 1,
        )
    except ProblemSearchError as e:
        response["weak_tags"] = [candidate["tag"] for candidate in candidates[: recommender.WANTED_TAG_COUNT]]
        response["error"] = str(e)
        return response
    response["recommendations"] = recommendations
    response["weak_tags"] = [recommendation["tag"] for recommendation in recommendations]
    if not recommendations:
        response["empty_reason"] = "no_match"
    return response


@router.post("/api/recommend/feedback", response_model=None)
def save_feedback(request: RecommendationFeedbackRequest) -> dict[str, bool]:
    if request.feedback not in dict(recommender.FEEDBACKS):
        raise HTTPException(status_code=400, detail="알 수 없는 반응입니다.")
    reference = require_problem_reference(request.platform, request.problem_reference)
    db.save_recommendation_feedback(request.platform, reference, request.feedback)
    return {"ok": True}


@router.delete("/api/recommend/feedback/{platform}", response_model=None)
def clear_feedback(platform: str) -> dict[str, bool]:
    db.clear_recommendation_feedback(require_platform(platform))
    return {"ok": True}


@router.delete("/api/recommend/feedback/{platform}/{problem_reference}", response_model=None)
def delete_feedback(platform: str, problem_reference: str) -> dict[str, bool]:
    platform = require_platform(platform)
    db.delete_recommendation_feedback(platform, require_problem_reference(platform, problem_reference))
    return {"ok": True}
