"""구글 로그인 흐름 — 구글로 보내고, 돌아온 인가 코드로 이메일을 확인해 세션 쿠키를 심는다.

인가 URL, state 와 nonce 대조, 토큰 교환, ID 토큰 검증(서명·발급자·대상·만료)은 Authlib 이 한다.
"""

import logging
from html import escape

import httpx2
from authlib.integrations.base_client import MismatchingStateError
from authlib.integrations.starlette_client import OAuth, OAuthError
from fastapi import APIRouter, FastAPI, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from starlette.middleware.sessions import SessionMiddleware

from config import settings
from login_gate import (
    SESSION_COOKIE,
    SESSION_TTL_SECONDS,
    get_allowed_emails,
    list_missing_login_settings,
    make_session,
)

logger = logging.getLogger("uvicorn.error")

router = APIRouter()

google = OAuth().register(
    "google",
    client_id=settings.google_client_id,
    client_secret=settings.google_client_secret,
    server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
    authorize_params={"prompt": "select_account"},
    client_kwargs={"scope": "openid email", "timeout": 10},
)

# ValueError 는 구글 응답이 JSON 이 아닐 때, KeyError 는 응답에 ID 토큰이 없어 userinfo 가 비었을 때 난다.
_GOOGLE_FAILURES = (OAuthError, httpx2.HTTPError, ValueError, KeyError)


def _is_secure() -> bool:
    return settings.application_url.startswith("https://")


def add_login_state_cookie(application: FastAPI) -> None:
    """Authlib 이 로그인 시작부터 콜백까지 state 와 nonce 를 맡기는 서명 쿠키를 붙인다. 로그인 세션 쿠키와는 별개다."""
    application.add_middleware(
        SessionMiddleware,
        secret_key=settings.google_client_secret,
        session_cookie="google_oauth_state",
        max_age=600,
        path="/auth/google",
        # 콜백은 구글에서 넘어오는 최상위 이동이라 Lax 여야 이 쿠키가 실린다.
        same_site="lax",
        https_only=_is_secure(),
    )


def _build_login_failed_page(message: str, status_code: int) -> HTMLResponse:
    return HTMLResponse(
        status_code=status_code,
        content=(
            '<!doctype html><meta charset="utf-8"><title>로그인 실패</title>'
            f'<p>{escape(message)}</p><p><a href="/auth/google">다시 로그인</a></p>'
        ),
    )


def _build_missing_settings_page() -> HTMLResponse | None:
    """로그인에 필요한 설정이 빠졌으면 503 안내. 게이트와 같은 기준(login_gate.list_missing_login_settings)이다."""
    missing = list_missing_login_settings()
    if not missing:
        return None
    return _build_login_failed_page(f"로그인 설정({'·'.join(missing)})이 없습니다. 서버 설정을 확인해주세요.", 503)


def _build_google_failure_page(error: Exception) -> HTMLResponse:
    logger.warning("구글 로그인 실패: %s (%s)", type(error).__name__, getattr(error, "error", None))
    return _build_login_failed_page("구글에서 로그인 정보를 받지 못했습니다. 다시 시도해주세요.", 502)


@router.get("/auth/google", response_model=None)
async def start_google_login(request: Request) -> HTMLResponse | RedirectResponse:
    if (page := _build_missing_settings_page()) is not None:
        return page
    try:
        return await google.authorize_redirect(request, f"{settings.application_url}/auth/google/callback")
    except _GOOGLE_FAILURES as e:
        return _build_google_failure_page(e)


@router.get("/auth/google/callback", response_model=None)
async def handle_google_login_callback(
    request: Request, code: str = "", error: str = ""
) -> HTMLResponse | RedirectResponse:
    if (page := _build_missing_settings_page()) is not None:
        return page
    incomplete_page = _build_login_failed_page("로그인이 완료되지 않았습니다. 다시 시도해주세요.", 400)
    if error or not code:
        return incomplete_page
    try:
        claims = (await google.authorize_access_token(request))["userinfo"]
    except MismatchingStateError:
        logger.warning("구글 로그인 콜백의 state 가 맞지 않는다")
        return incomplete_page
    except _GOOGLE_FAILURES as e:
        return _build_google_failure_page(e)
    email = str(claims.get("email") or "").lower()
    if claims.get("email_verified") is not True or email not in get_allowed_emails():
        logger.warning("허용되지 않은 계정의 로그인 시도")
        return _build_login_failed_page("이 구글 계정은 허용되지 않았습니다.", 403)
    response = RedirectResponse("/")
    # Lax — Strict 면 구글에서 넘어온 이동 직후의 / 요청에 쿠키가 실리지 않아 다시 로그인으로 돈다.
    response.set_cookie(
        SESSION_COOKIE,
        make_session(email),
        max_age=SESSION_TTL_SECONDS,
        path="/",
        httponly=True,
        samesite="lax",
        secure=_is_secure(),
    )
    return response
