"""OpenAI 호환 클라이언트 싱글턴과 응답 가드 — LLM 을 호출하는 모듈이 공유한다.

문제 뷰어는 한 요청에서 섹션 여러 개를 동시에 번역하므로 클라이언트 재사용의 이득이 크다.
"""

import threading
from functools import cache

from openai import OpenAI
from openai.types.chat import ChatCompletion

from clients.http_headers import require_header_value
from config import settings

# 리뷰·리포트·질문·힌트가 쓰는 모델. 번역은 더 싼 기본 모델을 따로 둔다(statement_translator.py).
GPT_MODEL = settings.openai_model or "gpt-4o"
# openai SDK 기본값은 read 600s·재시도 2회 — 제공자가 멎으면 워커가 수십 분 잡힌다.
# 실효 상한이 3×timeout + 백오프라 재시도 횟수도 함께 못박고, 둘 다 설정으로 노출한다.
_API_TIMEOUT_SECONDS = settings.openai_timeout_seconds
_MAX_RETRIES = settings.openai_max_retries


# 클라이언트는 프로세스에 하나만 둔다 — 호출마다 새로 만들면 httpx 커넥션 풀과 TLS
# 핸드셰이크를 매번 버린다. settings 는 기동 시 고정되므로 재생성할 이유가 없다.
# cache 는 동시에 온 첫 호출을 합치지 않아 잠근다.
_client_lock = threading.Lock()


def get_client() -> OpenAI:
    """프로세스가 함께 쓰는 클라이언트를 준다. 여러 스레드에서 동시에 불러도 된다. 키를 헤더에 넣을 수 없으면 ValueError."""
    with _client_lock:
        return _create_client()


@cache
def _create_client() -> OpenAI:
    return OpenAI(
        api_key=require_header_value("OPENAI_API_KEY", settings.openai_api_key),
        base_url=settings.openai_base_url or None,
        timeout=_API_TIMEOUT_SECONDS,
        max_retries=_MAX_RETRIES,
    )


def require_choice(response: ChatCompletion) -> None:
    """응답에 choices 가 없으면 사람이 읽을 수 있는 ValueError 를 던진다. **인덱싱보다 먼저 호출해야 한다.**

    choices 가 비면 인덱싱이 IndexError 로 새어 "list index out of range" 라는 해독 불가 500 이 된다.
    .env.example 은 Gemini 호환 엔드포인트를 대안으로 안내하며, 그 경우 응답 형태가 미묘하게 다를 수 있다.
    """
    if not getattr(response, "choices", None):
        raise ValueError("AI 응답에 결과가 없습니다. 제공자 설정(OPENAI_BASE_URL·모델)을 확인해주세요.")


def get_choice_text(response: ChatCompletion) -> str:
    """첫 choice 의 본문을 준다.

    content 가 None 인 응답(도구 호출만 담긴 경우 등)도 있으므로 `.strip()` 을 바로 붙이지 않는다 —
    AttributeError 로 새면 원인을 알 수 없다.
    """
    require_choice(response)
    return (response.choices[0].message.content or "").strip()
