"""LLM 상류 장애 응답에 제공자 응답 본문을 싣지 않는다.

openai SDK 의 `APIStatusError` 메시지는 `Error code: 401 - {제공자 응답 본문}` 형태로 본문을 그대로 싣는다.
OpenAI 호환 서드파티 엔드포인트는 그 본문 형태를 통제할 수 없고, `base_url` 이 내부 프록시면 그 주소도 함께 나간다.
"""

import httpx
import openai
import pytest
from fastapi import HTTPException

from routes.upstream_failures import run_llm

_SECRET_BODY = {"error": {"message": "Invalid key sk-SECRET123 at https://internal-proxy.corp"}}


def _raise_provider_error():
    request = httpx.Request("POST", "https://internal-proxy.corp/v1/chat/completions")
    response = httpx.Response(401, json=_SECRET_BODY, request=request)
    raise openai.AuthenticationError(f"Error code: 401 - {_SECRET_BODY}", response=response, body=_SECRET_BODY)


def test_run_llm_provider_status_error_detail_omits_provider_body():
    with pytest.raises(HTTPException) as caught:
        run_llm("코드 분석 실패", _raise_provider_error)

    assert "sk-SECRET123" not in caught.value.detail
    assert "internal-proxy" not in caught.value.detail
