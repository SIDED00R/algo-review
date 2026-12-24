import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from sqlalchemy.exc import OperationalError, SQLAlchemyError
from sqlalchemy.exc import TimeoutError as SQLTimeoutError

import db
from application_metadata import build_application_metadata_script_json
from config import settings
from db.connection import open_session
from login_gate import LoginGateMiddleware
from routes import (
    drafts,
    execute,
    github_connection,
    github_push,
    google_login,
    history,
    import_codeforces,
    import_github,
    import_leetcode,
    import_sources,
    language_solutions,
    leetcode_judge,
    pending_review,
    problem_ask,
    problem_boj,
    problem_codeforces,
    problem_hint,
    problem_leetcode,
    problem_lookup,
    problem_marks,
    problem_samples,
    problems,
    recommend,
    report,
    rereview,
    review,
    saved_problems,
    similar_weaknesses,
    solved,
    statistics,
)

logger = logging.getLogger("uvicorn.error")

_ALLOWED_ORIGINS = [origin.strip() for origin in settings.cors_origins.split(",") if origin.strip()]
_STATIC_DIRECTORY = Path(__file__).parent / "static"
# 정적 자산 캐시 버전 — index.html 의 `?v=__V__` 를 기동 시 한 번 치환한다.
# Cloud Run 의 K_REVISION 을 토큰으로 쓴다. 로컬에는 없어 static/ 최근 mtime 으로 대체한다
# (index.html 만 보면 JS/CSS 만 고쳤을 때 토큰이 그대로다).
_ASSET_VERSION = os.getenv("K_REVISION") or str(
    int(max(path.stat().st_mtime for path in _STATIC_DIRECTORY.rglob("*") if path.is_file()))
)
# 화면이 쓰는 선택지·등급표(application_metadata)와 아이콘 모음(icons.svg)도 같은 때 한 번 실어 둔다.
# 아이콘은 문서 안에 있어야 `<use href="#i-이름">` 으로 부를 수 있다.
_INDEX_HTML = (
    (_STATIC_DIRECTORY / "index.html")
    .read_text(encoding="utf-8")
    .replace("__V__", _ASSET_VERSION)
    .replace("__ICONS__", (_STATIC_DIRECTORY / "icons.svg").read_text(encoding="utf-8"))
    .replace("__APPLICATION_METADATA__", build_application_metadata_script_json())
)


@asynccontextmanager
async def _manage_lifespan(application: FastAPI) -> AsyncIterator[None]:
    try:
        db.run_migrations()
    except OperationalError as e:
        # 온디맨드 DB 가 정지 상태여도 기동은 계속한다. **연결 실패만** 흘려보낸다 —
        # except Exception 으로 넓히면 DDL 오류·upgrade 경합까지 warning 한 줄로 덮인다.
        logger.warning("DB 연결 실패로 마이그레이션 건너뜀 (온디맨드 정지 상태일 수 있음): %s", e)
    yield


application = FastAPI(title="알고리즘 코드 리뷰 & 문제 추천", lifespan=_manage_lifespan)


# 커넥션 풀 고갈은 OperationalError 가 아니라 sqlalchemy.exc.TimeoutError 다 — 같은
# "지금은 DB 를 못 쓴다" 상황이므로 함께 503 으로 보낸다.
@application.exception_handler(SQLTimeoutError)
async def _handle_pool_timeout(request: Request, error: SQLTimeoutError):
    logger.warning("DB 커넥션 풀 대기 시간 초과: %s", error)
    return JSONResponse(
        status_code=503,
        content={"detail": "데이터베이스가 혼잡합니다. 잠시 후 다시 시도해주세요."},
    )


@application.exception_handler(OperationalError)
async def _handle_db_unavailable(request: Request, error: OperationalError):
    # 온디맨드 DB 정지 등으로 연결이 안 되면 500 대신 503 + 안내를 준다.
    logger.warning("DB 연결 실패: %s", error)
    return JSONResponse(
        status_code=503,
        content={
            "detail": "데이터베이스에 연결할 수 없습니다 (온디맨드 정지 상태일 수 있습니다). 잠시 후 다시 시도해주세요."
        },
    )


@application.exception_handler(Exception)
async def _handle_unhandled_exception(request: Request, error: Exception):
    # ServerErrorMiddleware 가 예외를 재-raise 하고 uvicorn 이 같은 로거로 트레이스백을 한 번
    # 더 남긴다 — 여기서 exception() 을 쓰면 1건당 트레이스백이 2개가 된다.
    logger.error("처리되지 않은 예외: %r", error)
    return JSONResponse(status_code=500, content={"detail": "서버 내부 오류가 발생했습니다."})


# 목록 응답이 커질 수 있다. minimum_size 아래는 그대로 통과한다.
application.add_middleware(GZipMiddleware, minimum_size=1024)

# 운영은 허용한 구글 계정으로 로그인한 요청만 받는다 — 라우터에 닿기 전에 막는다.
application.add_middleware(LoginGateMiddleware)
google_login.add_login_state_cookie(application)

application.add_middleware(
    CORSMiddleware,
    allow_origins=_ALLOWED_ORIGINS,
    allow_credentials=True,
    allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
    allow_headers=["Content-Type", "Authorization"],
)

application.mount("/static", StaticFiles(directory=_STATIC_DIRECTORY), name="static")

application.include_router(github_connection.router)
application.include_router(review.router)
application.include_router(pending_review.router)
application.include_router(rereview.router)
application.include_router(github_push.router)
application.include_router(problem_codeforces.router)
application.include_router(problem_leetcode.router)
application.include_router(problem_boj.router)
application.include_router(problem_lookup.router)
application.include_router(problem_samples.router)
application.include_router(problem_hint.router)
application.include_router(problem_marks.router)
application.include_router(saved_problems.router)
application.include_router(execute.router)
application.include_router(recommend.router)
application.include_router(history.router)
application.include_router(similar_weaknesses.router)
application.include_router(solved.router)
application.include_router(import_github.router)
application.include_router(import_codeforces.router)
application.include_router(import_leetcode.router)
application.include_router(import_sources.router)
application.include_router(leetcode_judge.router)
application.include_router(statistics.router)
application.include_router(report.router)
application.include_router(problems.router)
application.include_router(drafts.router)
application.include_router(language_solutions.router)
application.include_router(problem_ask.router)
application.include_router(google_login.router)


@application.get("/health", response_model=None)
def get_health() -> dict[str, str]:
    # 경로는 /health — Cloud Run GFE 가 /healthz 를 가로채 컨테이너까지 오지 않는다.
    # 상태코드는 항상 200(프로브가 온디맨드 DB 정지에 묶이면 안 된다). db 필드는 진단용.
    try:
        with open_session() as session:
            session.execute(text("SELECT 1"))
    except (SQLAlchemyError, ValueError, ImportError):
        db_status = "unavailable"
    else:
        db_status = "ok"
    return {"status": "ok", "db": db_status}


@application.get("/", response_model=None)
def get_index() -> HTMLResponse:
    # 셸 문서는 항상 재검증한다 — 자산 URL 이 이 안에 박혀 있어 이게 캐시되면 새 버전이 안 보인다.
    return HTMLResponse(_INDEX_HTML, headers={"Cache-Control": "no-cache"})
