FROM python:3.13-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# claude-agent-sdk 는 버전을 고정하지 않는다(ARCHITECTURE.md 보안 경계 15번). 고정된 다른 의존성과 부딪히면
# pip 는 실패하지 않고 옛 SDK 로 내려가므로, 최신이 아니면 빌드를 멈춘다. 인덱스 조회가 실패하면 통과한다.
RUN if pip list --no-cache-dir --outdated --disable-pip-version-check | grep -i '^claude-agent-sdk '; then \
        echo "claude-agent-sdk 가 PyPI 최신이 아니다 — 고정된 의존성과 부딪히는지 확인한다" >&2; exit 1; \
    fi

COPY . .

# non-root 로 돌려 /app 코드 변조와 root 전용 자원 접근을 막는다.
# /app 은 root 소유로 남겨(chown 하지 않는다) appuser 에게 읽기·실행만 준다.
#
# ⚠ non-root 는 `/proc/1/environ` 을 막지 못한다. USER 가 CMD 앞에 있으므로 uvicorn(PID 1)도
# appuser 로 뜨고, 같은 uid 면 /proc/<pid>/environ 을 읽을 수 있다. 그래서 임의 코드 실행은
# 이 이미지 안에서 하지 않고 `EXECUTOR_URL` 의 실행 전용 서비스로 위임한다 —
# 자세한 이유는 routes/execute.py 주석 참조.
ENV PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 1000 appuser
USER appuser

EXPOSE 8080

# PORT 는 Cloud Run 이 주입한다. 하드코딩하면 서비스가 다른 포트로 설정될 때 컨테이너가
# 트래픽을 받지 못한다. 셸 폼이라 ${PORT} 가 확장되고, 미설정 로컬에서는 8080 이다.
CMD exec python -m uvicorn server:application --host 0.0.0.0 --port ${PORT:-8080}
