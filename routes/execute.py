"""'예제 실행' 엔드포인트.

실행 자체는 하지 않고 격리된 실행 전용 서비스(`EXECUTOR_URL`)로 위임한다. 앱 프로세스
옆에서 임의 코드를 돌리면 자식이 앱과 같은 uid·같은 네트워크 네임스페이스에 있어
메타데이터 서버(→ SA 토큰)와 `/proc/1/environ`(→ 앱 환경변수 전체)에 도달한다.

`EXECUTOR_URL` 이 없으면 403 이다.
"""

import logging
import threading
import time

import requests
from fastapi import APIRouter, HTTPException, Request

from config import settings
from routes.api_schemas import ExecuteRequest
from routes.rate_limit import RateLimiter

router = APIRouter()
logger = logging.getLogger("uvicorn.error")

_METADATA_IDENTITY_URL = "http://metadata.google.internal/computeMetadata/v1/instance/service-accounts/default/identity"
# ID 토큰 수명은 1시간이다. 만료 판정을 JWT 파싱에 맡기지 않고 넉넉히 짧게 잡아 재발급한다.
_TOKEN_TTL_SECONDS = 1800


class _IdentityTokens:
    """실행 서비스 호출용 ID 토큰. 다른 대상의 토큰을 보내면 401 이라 대상(audience)마다 따로 둔다."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        # audience → (토큰, 만료 시각)
        self._token_by_audience: dict[str, tuple[str, float]] = {}

    def get_token(self, audience: str) -> str:
        now = time.time()
        with self._lock:
            token, expires_at = self._token_by_audience.get(audience, ("", 0.0))
        if expires_at > now:
            return token
        token = _fetch_identity_token(audience)
        with self._lock:
            self._token_by_audience[audience] = (token, now + _TOKEN_TTL_SECONDS)
        return token


_identity_tokens = _IdentityTokens()
# 이 엔드포인트에는 사용자 인증이 없다 — 남용을 IP 단위로만 막을 수 있다. 실행 서비스의 max-instances 가
# 비용 상한이고, 이쪽은 한 명이 그 상한을 독점하지 못하게 한다. 전체 상한은 IP 를 위조해도 넘지 못한다.
_rate_limiter = RateLimiter(
    per_client_limit=30,
    total_limit=120,
    max_clients=4096,
    message="실행 요청이 너무 잦습니다. 잠시 후 다시 시도해주세요.",
)


def _get_client_ip(request: Request) -> str:
    # Cloud Run 은 GFE 를 거치므로 request.client 는 프록시 주소다. XFF 첫 항목은 앞단이
    # 버리지 않아 요청자가 정할 수 있다 — 개별 한도용 키일 뿐 신뢰 경계가 아니다.
    forwarded = request.headers.get("x-forwarded-for", "")
    if forwarded:
        return forwarded.split(",")[0].strip()
    return request.client.host if request.client else "unknown"


def reset_rate_limit() -> None:
    """프로세스 로컬 호출 기록을 비운다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
    _rate_limiter.clear()


def _fetch_identity_token(audience: str) -> str:
    """Cloud Run 메타데이터 서버에서 ID 토큰을 받는다."""
    response = requests.get(
        _METADATA_IDENTITY_URL,
        params={"audience": audience, "format": "full"},
        headers={"Metadata-Flavor": "Google"},
        timeout=5,
    )
    response.raise_for_status()
    return response.text.strip()


def _delegate_to_executor(base_url: str, execute_request: ExecuteRequest) -> dict:
    payload = {
        "code": execute_request.code,
        "language": execute_request.language,
        "stdin": execute_request.stdin,
        "timeout_seconds": execute_request.timeout_seconds,
    }
    try:
        token = _identity_tokens.get_token(base_url)
        response = requests.post(
            f"{base_url}/run",
            json=payload,
            headers={"Authorization": f"Bearer {token}"},
            # 실행 자체의 상한(10초)에 컴파일·콜드스타트 몫을 더한다.
            timeout=execute_request.timeout_seconds + 60,
        )
    except requests.RequestException as e:
        # 예외 원문에는 요청 URL 과 토큰 헤더가 실릴 수 있다 — 타입만 로그로 보낸다.
        logger.warning("실행 서비스 호출 실패: %s", type(e).__name__)
        raise HTTPException(status_code=502, detail="코드 실행 서비스에 연결할 수 없습니다.") from None
    if response.status_code == 400:
        raise HTTPException(status_code=400, detail=f"지원하지 않는 언어: {execute_request.language}")
    if response.status_code != 200:
        logger.warning("실행 서비스가 %s 응답: %s", response.status_code, response.text[:200])
        raise HTTPException(status_code=502, detail="코드 실행 서비스가 오류를 반환했습니다.")
    try:
        return response.json()
    except ValueError:
        # 200 인데 본문이 JSON 이 아니면 앞단(프록시·GFE)이 응답을 갈아치운 것이다.
        logger.warning("실행 서비스가 JSON 이 아닌 200 을 줬다: %s", response.text[:200])
        raise HTTPException(status_code=502, detail="코드 실행 서비스가 오류를 반환했습니다.") from None


@router.post("/api/execute", response_model=None)
def execute_code(execute_request: ExecuteRequest, request: Request) -> dict:
    _rate_limiter.enforce(_get_client_ip(request))
    if settings.executor_url:
        return _delegate_to_executor(settings.executor_url.rstrip("/"), execute_request)
    raise HTTPException(status_code=403, detail="코드 실행이 비활성화되어 있습니다.")
