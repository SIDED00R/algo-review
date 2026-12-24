"""상류(외부 서비스·LLM) 실패를 HTTP 응답으로 매핑한다."""

import logging
from collections.abc import Callable
from typing import Any

from fastapi import HTTPException

logger = logging.getLogger("uvicorn.error")


def build_upstream_failure(action: str, error: Exception) -> HTTPException:
    """상류 실패를 502 응답으로 바꾼다. 응답에는 타입명만 싣고 원문은 로그에 남긴다.

    openai SDK 의 `APIStatusError` 메시지에는 제공자 응답 본문이 그대로 들어간다.
    """
    logger.exception("%s", action)
    return HTTPException(status_code=502, detail=f"{action} ({type(error).__name__})")


def run_llm[Result](action: str, call: Callable[..., Result], *args: Any, **kwargs: Any) -> Result:
    """LLM 호출의 예외를 HTTP 응답으로 바꾼다.

    llm 모듈이 만든 사용자용 안내(ValueError)는 본문을 그대로 502 로 보내고, 그 밖의 예외는 타입명만 노출한다.
    HTTPException 은 먼저 통과시킨다 — 삼키면 호출부가 만든 400 이 502 로 바뀐다.
    """
    try:
        return call(*args, **kwargs)
    except HTTPException:
        raise
    except ValueError as e:
        raise HTTPException(status_code=502, detail=str(e)) from e
    except Exception as e:
        raise build_upstream_failure(action, e) from e
