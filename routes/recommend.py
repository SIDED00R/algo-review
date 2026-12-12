import problem_pool
import recommender
from clients import ProblemSearchError
from fastapi import APIRouter, HTTPException, Query

from routes.helpers import average_difficulty, require_platform, unsupported_platform_400
from demo_mode import (IS_DEMO, DEMO_RECOMMEND_AVG, DEMO_RECOMMENDATIONS, DEMO_RECOMMENDATIONS_BOJ,
                       DEMO_RECOMMENDATIONS_LC)

router = APIRouter()

_DEMO_BY_PLATFORM = {"boj": DEMO_RECOMMENDATIONS_BOJ, "codeforces": DEMO_RECOMMENDATIONS,
                     "leetcode": DEMO_RECOMMENDATIONS_LC}


@router.get("/api/recommend")
def get_recommendations(platform: str = Query("codeforces"), exclude: str = Query(""),
                        min_level: int | None = Query(None, alias="min"),
                        max_level: int | None = Query(None, alias="max")):
    """min·max 를 생략하면 평균 난이도로 범위를 자동으로 정한다."""
    # 기본값이 codeforces 라 빈 값만 먼저 채우고 검증은 공용 헬퍼에 맡긴다 —
    # 검증 진입점이 갈리면 케이스 정규화·오류 문구가 라우터마다 달라진다.
    platform = require_platform(platform or "codeforces")
    try:
        problem_pool.check_level_range(platform, min_level, max_level)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e

    if IS_DEMO:
        return _demo_recommendations(platform, min_level, max_level)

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
                    pass
            elif platform == "codeforces":
                # 저장 시 normalize_codeforces_problem_ref 가 대문자화하므로 여기서도 맞춘다 —
                # `?exclude=4a` 가 저장된 `4A` 와 매칭되지 않으면 제외가 조용히 무효가 된다.
                extra_exclude.add(raw.upper())
            elif platform == "leetcode":
                # 저장된 problem_ref 는 소문자 slug 다.
                extra_exclude.add(raw.lower())
            else:
                raise unsupported_platform_400(platform)

    try:
        avg, has_avg, tier_name = average_difficulty(platform)
    except ValueError as e:
        # average_difficulty 는 미지원 플랫폼에만 ValueError 를 낸다.
        raise HTTPException(status_code=400, detail=str(e))

    # 응답에 싣는 평균. 추천 범위는 원래 평균값(BOJ 평균 티어 / CF 평균 레이팅)으로 계산한다 —
    # 기록이 없으면 평균은 추천용 기본값이라 화면에는 0 으로 낸다. CF 는 tier_name(CF 1200)으로만 보인다.
    display_avg_tier = 0 if platform == "codeforces" or not has_avg else avg
    band = recommender.bands(platform, avg, min_level, max_level)

    # 키 집합을 분기마다 같게 유지한다 — 다르면 프론트가 방어 코드로 메꾸게 되고,
    # 나중에 키 하나를 지워도 아무 데서도 드러나지 않는다.
    # empty_reason: 추천이 빈 이유 — no_history(태그 달린 기록 없음) / no_match(범위 안에 안 푼 문제 없음).
    # 검색 실패는 error 에 싣는다(themes 응답과 같은 계약).
    resp = {"avg_tier": display_avg_tier, "tier_name": tier_name,
            "tier_range": recommender.range_description(platform, band),
            "range": {"min": band[0], "max": band[3]},
            "weak_tags": [], "recommendations": [], "platform": platform, "error": "", "empty_reason": ""}

    candidates = recommender.weak_core_tags(platform, avg)
    if not candidates:
        resp["empty_reason"] = "no_history"
        return resp
    try:
        recs = recommender.get_recommendations(candidates, platform, band, extra_exclude, avg=avg)
    except ProblemSearchError as e:
        resp["weak_tags"] = [c["tag"] for c in candidates[:recommender.WANT_TAGS]]
        resp["error"] = str(e)
        return resp
    resp["recommendations"] = recs
    resp["weak_tags"] = [rec["tag"] for rec in recs]
    if not recs:
        resp["empty_reason"] = "no_match"
    return resp


def _demo_recommendations(platform: str, min_level: int | None, max_level: int | None) -> dict:
    """데모 데이터로 같은 모양의 응답을 만든다. 범위를 주면 그 안의 문제만 남긴다."""
    demo = _DEMO_BY_PLATFORM.get(platform)
    if demo is None:
        raise unsupported_platform_400(platform)
    if min_level is None and max_level is None:
        return {**demo, "platform": platform}
    band = recommender.bands(platform, DEMO_RECOMMEND_AVG[platform], min_level, max_level)
    recs = []
    for rec in demo["recommendations"]:
        problems = problem_pool.filter_range(platform, rec["problems"], band[0], band[3])
        if problems:
            recs.append({**rec, "problems": problems})
    return {**demo, "platform": platform, "tier_range": recommender.range_description(platform, band),
            "range": {"min": band[0], "max": band[3]}, "recommendations": recs,
            "weak_tags": [rec["tag"] for rec in recs], "empty_reason": "" if recs else "no_match"}
