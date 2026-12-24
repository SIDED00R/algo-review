import hashlib
import hmac
import logging
import secrets
import time

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import RedirectResponse

import clients as api_client
import db
from config import settings
from routes.api_schemas import SetRepositoryRequest
from routes.upstream_failures import build_upstream_failure

_logger = logging.getLogger("uvicorn.error")

router = APIRouter()

_STATE_TTL_SECONDS = 300
_HMAC_KEY = settings.github_client_secret.encode() or secrets.token_bytes(32)


class _UsedNonces:
    """이미 쓴 nonce. 프로세스 로컬이라 인스턴스가 둘 이상이면 재사용 차단도 인스턴스별로만 성립한다."""

    def __init__(self) -> None:
        # nonce → 만료 시각
        self._expires_at_by_nonce: dict[str, float] = {}

    def is_used(self, nonce: str) -> bool:
        return self._expires_at_by_nonce.get(nonce, 0.0) > time.time()

    def consume(self, nonce: str) -> None:
        """nonce 를 쓴 것으로 기록하고 만료된 것을 지운다. 계정 저장에 성공한 뒤에만 부른다."""
        now = time.time()
        self._expires_at_by_nonce[nonce] = now + _STATE_TTL_SECONDS
        # 스냅샷을 뜬다 — 동시 콜백이 겹치면 순회 중 크기가 바뀌어 RuntimeError 가 난다.
        expired = [key for key, expires_at in list(self._expires_at_by_nonce.items()) if expires_at <= now]
        for key in expired:
            self._expires_at_by_nonce.pop(key, None)


_used_nonces = _UsedNonces()


def _create_state() -> tuple[str, str]:
    """서명한 OAuth state 를 만든다.

    호출부가 state 를 다시 파싱하지 않게 nonce 를 함께 돌려준다.

    Returns:
        (state, 그 안의 nonce).
    """
    nonce = secrets.token_urlsafe(16)
    timestamp = str(int(time.time()))
    signature = hmac.new(_HMAC_KEY, f"{nonce}.{timestamp}".encode(), hashlib.sha256).hexdigest()
    return f"{nonce}.{timestamp}.{signature}", nonce


def _validate_state(state: str) -> tuple[bool, str]:
    """state 의 서명, 만료, 재사용을 확인한다. nonce 를 소비하지는 않는다.

    Returns:
        (유효한지, nonce).
    """
    try:
        nonce, timestamp, signature = state.split(".", 2)
    except ValueError:
        return False, ""
    if not state.isascii():
        return False, ""
    expected = hmac.new(_HMAC_KEY, f"{nonce}.{timestamp}".encode(), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, signature):
        return False, ""
    if (time.time() - int(timestamp)) >= _STATE_TTL_SECONDS:
        return False, ""
    if _used_nonces.is_used(nonce):
        return False, ""
    return True, nonce


def _get_github_oauth_settings():
    return settings.github_client_id, settings.github_client_secret, settings.application_url


@router.get("/auth/github", response_model=None)
def start_github_oauth() -> RedirectResponse:
    client_id, _, application_url = _get_github_oauth_settings()
    if not client_id:
        raise HTTPException(status_code=500, detail="GITHUB_CLIENT_ID가 설정되지 않았습니다.")
    state, nonce = _create_state()
    callback_url = f"{application_url}/auth/github/callback"
    github_url = (
        f"https://github.com/login/oauth/authorize"
        f"?client_id={client_id}&scope=repo&redirect_uri={callback_url}&state={state}"
    )
    redirect = RedirectResponse(github_url)
    # nonce를 HttpOnly 쿠키로 브라우저에 바인딩 — 다른 브라우저의 콜백 재사용 차단
    redirect.set_cookie(
        key="oauth_nonce",
        value=nonce,
        httponly=True,
        samesite="lax",
        secure=application_url.startswith("https://"),
        max_age=_STATE_TTL_SECONDS,
        path="/",
    )
    return redirect


def _save_github_account(token: str) -> str:
    """토큰 주인의 계정을 저장하고 사용자 이름을 돌려준다."""
    user = api_client.get_github_user(token)
    username = user.get("login", "")
    # 다른 계정으로 다시 연결하면 저장소를 비우고 새로 고르게 한다. 남기면(단일 행 설계) 새로 연결한 계정의
    # 토큰이 **이전 사용자가 고른 저장소**와 짝지어진다. 같은 계정이면 그 계정이 고른 저장소라 유지한다.
    previous = db.get_github_settings()
    same_account = bool(username) and previous is not None and previous["github_username"] == username
    target_repository = previous["target_repository"] if same_account else ""
    db.save_github_settings(access_token=token, github_username=username, target_repository=target_repository)
    return username


@router.get("/auth/github/callback", response_model=None)
def handle_github_oauth_callback(
    request: Request, code: str = "", error: str = "", state: str = ""
) -> RedirectResponse:
    client_id, client_secret, application_url = _get_github_oauth_settings()
    if error or not code:
        return RedirectResponse(f"{application_url}/?github=error")
    # 쿠키 nonce와 state nonce가 일치해야 콜백이 같은 브라우저에서 시작됐음을 보장
    cookie_nonce = request.cookies.get("oauth_nonce", "")
    state_nonce = state.split(".")[0] if state else ""
    # compare_digest 는 non-ASCII str 에 TypeError 를 던진다 — state 쿼리와 oauth_nonce 쿠키 모두 요청자가
    # 정하는 임의 문자열이다(쿠키는 `"\351"` 같은 8진 이스케이프로도 비ASCII 가 된다). 이 경로의 정상 실패는 리다이렉트다.
    if (
        not cookie_nonce
        or not cookie_nonce.isascii()
        or not state_nonce.isascii()
        or not hmac.compare_digest(cookie_nonce, state_nonce)
    ):
        _logger.warning("GitHub OAuth callback: nonce mismatch (possible CSRF)")
        return RedirectResponse(f"{application_url}/?github=error")
    valid, nonce = _validate_state(state)
    if not valid:
        _logger.warning("GitHub OAuth callback: invalid or expired state token")
        return RedirectResponse(f"{application_url}/?github=error")
    try:
        token = api_client.exchange_github_code(code, client_id, client_secret)
        username = _save_github_account(token)
    except Exception:
        _logger.exception("GitHub OAuth callback failed")
        # nonce를 소비하지 않아 재시도 가능
        return RedirectResponse(f"{application_url}/?github=error")
    # 트랜잭션 성공 후 nonce 소비 — 이후 같은 state로 재진입 불가
    _used_nonces.consume(nonce)
    redirect = RedirectResponse(f"{application_url}/?github=connected&user={username}")
    redirect.delete_cookie("oauth_nonce", path="/")
    return redirect


@router.get("/auth/github/status", response_model=None)
def get_github_status() -> dict:
    github_settings = db.get_github_settings()
    if not github_settings:
        return {"connected": False}
    return {
        "connected": True,
        "username": github_settings["github_username"],
        "target_repository": github_settings["target_repository"],
    }


@router.post("/auth/github/repo", response_model=None)
def set_github_repository(request: SetRepositoryRequest) -> dict:
    if not db.get_github_settings():
        raise HTTPException(status_code=400, detail="GitHub 연결 먼저 해주세요.")
    db.update_github_target_repository(request.repository)
    return {"ok": True, "target_repository": request.repository}


@router.delete("/auth/github", response_model=None)
def disconnect_github() -> dict[str, bool]:
    db.delete_github_settings()
    return {"ok": True}


@router.get("/auth/github/repos", response_model=None)
def get_github_repositories() -> dict[str, list[dict]]:
    github_settings = db.get_github_settings()
    if not github_settings:
        raise HTTPException(status_code=400, detail="GitHub 연결이 필요합니다.")
    try:
        repositories = api_client.get_github_user_repositories(github_settings["access_token"])
    except Exception as e:
        raise build_upstream_failure("레포지토리 조회 실패", e) from e
    return {"repositories": repositories}
