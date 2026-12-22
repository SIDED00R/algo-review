import asyncio
import logging

import problem_pool
import themes as theme_service
from platforms import PLATFORMS

logger = logging.getLogger("uvicorn.error")

WARMUP_DELAY_SECONDS = 0.5  # 외부 API 예절 간격 + 이벤트 루프 양보


async def warm_theme_caches() -> None:
    """기동 직후 백그라운드에서 플랫폼×테마의 기본 범위 문제 풀 캐시를 채운다.
    기본 범위 밖 그룹(백준 다이아·루비)은 그 범위를 고른 첫 요청이 채운다.
    신선한 캐시는 get_group 이 fetch 없이 통과시키므로 반복 기동에 안전하고,
    운영(Cloud SQL)에서는 하루 중 첫 인스턴스만 실제 fetch를 수행한다."""
    for platform in PLATFORMS:
        groups = problem_pool.get_groups_in_range(platform, *theme_service.DEFAULT_RANGE[platform])
        for theme in theme_service.THEMES:
            if not theme_service.is_theme_supported(platform, theme):
                continue
            tag = theme_service.get_theme_tag(platform, theme)
            for group in groups:
                try:
                    # 신선도 확인도 DB 를 친다 — try 밖에 두면 온디맨드 DB 정지 상태에서
                    # 첫 항목의 OperationalError 가 이 코루틴을 통째로 끝낸다. 그 태스크는
                    # fire-and-forget 이라 "never retrieved" 경고조차 뜨지 않아 무흔적이다.
                    if await asyncio.to_thread(problem_pool.is_group_fresh, platform, tag, group):
                        continue  # 외부 호출이 없다 — 예절 간격도 필요 없다
                    await asyncio.to_thread(problem_pool.get_group, platform, tag, group)
                except Exception as e:  # noqa: BLE001 항목별 처리
                    logger.warning("테마 캐시 예열 실패 %s/%s/%s: %s", platform, theme["id"], group, e)
                await asyncio.sleep(WARMUP_DELAY_SECONDS)
    logger.info("테마 캐시 예열 완료")
