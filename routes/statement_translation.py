"""문제 뷰어 라우터 공용 — 본문 한 덩어리를 번역하고, 안 되면 원문을 돌려준다."""

import asyncio
import logging

from llm.statement_translator import MAX_TRANSLATE_CHARACTERS, translate_statement

logger = logging.getLogger("uvicorn.error")


async def translate_or_keep_original(
    text: str, title: str, *, source: str, html: bool = False, latex: bool = False
) -> tuple[str, bool]:
    """본문을 한국어로 번역하고, 너무 길거나 실패하면 원문을 돌려준다.

    인자는 translate_statement 와 같다.

    Returns:
        (보여 줄 본문, 번역 성공 여부). 번역할 글이 없으면 성공이다.
    """
    if not text:
        return "", True
    if len(text) > MAX_TRANSLATE_CHARACTERS:
        # 유료 호출이다 — 상한이 없으면 긴 본문을 순회하는 것만으로 과금이 늘어난다.
        return text, False
    try:
        # 동기 호출이라 이벤트 루프를 막지 않게 스레드로 뺀다.
        translated = await asyncio.to_thread(translate_statement, text, title, source=source, html=html, latex=latex)
        return translated, True
    except Exception as e:  # noqa: BLE001 항목별 처리(번역 실패는 원문으로 폴백)
        logger.warning("%s 본문 번역 실패, 원문으로 대신한다: %s: %s", source, type(e).__name__, e)
        return text, False
