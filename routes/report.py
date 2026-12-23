from fastapi import APIRouter, HTTPException

import db
from definitions import weakness_types
from definitions.review_efficiency import PENDING_EFFICIENCY
from llm import cumulative_report
from routes.average_difficulty import get_average_difficulty
from routes.request_validation import build_unsupported_platform_response, require_openai_key, require_platform
from routes.upstream_failures import run_llm
from services import recommender

router = APIRouter()

# 화면이 날짜로 고를 수 있는 리포트 수. 더 오래된 것은 저장돼 있어도 목록에 내지 않는다.
_REPORT_LIST_LIMIT = 50
_REPORT_WEAK_TAG_COUNT = 3


@router.get("/api/reports", response_model=None)
def list_reports(platform: str = "boj") -> dict[str, list[dict]]:
    """저장된 리포트를 최근 것부터 준다."""
    return {"reports": db.get_reports(require_platform(platform), _REPORT_LIST_LIMIT)}


@router.post("/api/reports", response_model=None)
def create_report(platform: str = "boj") -> dict:
    """리포트를 새로 만들어 저장하고 돌려준다."""
    # 입력 검증이 환경 검사보다 앞이다 — 반대면 키 없는 서버에서 잘못된 platform 이 500 이 된다.
    # 플랫폼은 statistics.py 와 같이 명시 파라미터로 받는다.
    platform = require_platform(platform)
    require_openai_key()

    # tag_statistics 와 history 는 같은 플랫폼이어야 짝이 맞는다 — get_cumulative_analysis 가
    # 태그 통계와 최근 풀이 기록을 함께 프롬프트에 넣는다.
    if platform == "boj":
        tag_statistics = db.get_tag_statistics()
    elif platform in ("codeforces", "leetcode"):
        tag_statistics = db.get_platform_tag_statistics(platform)
    else:
        raise build_unsupported_platform_response(platform)
    if not tag_statistics:
        # 자료 없음을 400 으로 낸다 — 프론트(report.js)가 이 코드를 안내 문구 조건으로 쓴다.
        raise HTTPException(status_code=400, detail="아직 저장된 기록이 없습니다.")

    # 대기 행은 판정이 없어 프롬프트에 '→ pending' 으로 새어 나간다 — 리포트에서는 제외한다.
    history = [
        review for review in db.get_review_history(20, platform=platform) if review["efficiency"] != PENDING_EFFICIENCY
    ][:10]
    weaknesses = weakness_types.group_weaknesses(db.get_weaknesses(platform))
    weak_tags = _find_weak_tags(platform)

    content = run_llm(
        "리포트 생성 실패", cumulative_report.get_cumulative_analysis, tag_statistics, history, weaknesses
    )
    return db.save_report(platform, content, weak_tags)


def _find_weak_tags(platform: str) -> list[dict]:
    """추천이 고르는 순서의 약한 분야. 리포트에서 바로 그 분야를 추천받는 데 쓴다."""
    average, _ = get_average_difficulty(platform)
    candidates = recommender.find_weak_core_tags(platform, average)[:_REPORT_WEAK_TAG_COUNT]
    return [{"tag": candidate["tag"], "search_tag": candidate["search_tag"]} for candidate in candidates]


@router.delete("/api/reports/{report_id}", response_model=None)
def delete_report(report_id: int) -> dict[str, bool]:
    if not db.delete_report(report_id):
        raise HTTPException(status_code=404, detail="이미 지운 리포트입니다.")
    return {"ok": True}
