FROM python:3.13-slim AS toolchains

# Go·Rust 툴체인. 버전과 체크섬을 고정한다 — 받는 도구(curl·xz)는 이 단계에만 남는다.
ARG GO_VERSION=1.27.5
ARG GO_SHA256=174b28eaedab04ef98bf14ee72d24122d14f66fcde618c76028b61d9f88fff91
ARG RUST_VERSION=1.100.1
ARG RUSTC_SHA256=e8e8f0a79da23a7526aea34f2da59e96ea8f51e4ef5e5a3831f71f41e63a495e
ARG RUST_STD_SHA256=27c6ff8ce7d6a968dc98c74e0c214a92a1e7b61d7c2b027189040bc649a4bdc1

RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl xz-utils \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /download
RUN curl -fsSLo go.tar.gz "https://dl.google.com/go/go${GO_VERSION}.linux-amd64.tar.gz" \
    && echo "${GO_SHA256}  go.tar.gz" | sha256sum -c - \
    && tar -C /opt -xzf go.tar.gz
RUN for component in "rustc:${RUSTC_SHA256}" "rust-std:${RUST_STD_SHA256}"; do \
        name="${component%%:*}-${RUST_VERSION}-x86_64-unknown-linux-gnu"; \
        curl -fsSLo "$name.tar.xz" "https://static.rust-lang.org/dist/$name.tar.xz" \
        && echo "${component#*:}  $name.tar.xz" | sha256sum -c - \
        && tar -xJf "$name.tar.xz" \
        && "./$name/install.sh" --prefix=/opt/rust --disable-ldconfig || exit 1; \
    done

# 실행기는 `go` 명령을 쓰지 않고 컴파일러·링커를 직접 부른다(runner.py `_run_go`). 그래서 표준
# 라이브러리를 여기서 미리 컴파일하고, 패키지 → 컴파일 결과 경로 표(importcfg)를 만들어 둔다.
RUN mkdir /opt/go-std \
    && CGO_ENABLED=0 GOCACHE=/opt/go-std/cache /opt/go/bin/go list -export -deps \
        -f '{{if .Export}}packagefile {{.ImportPath}}={{.Export}}{{end}}' std > /opt/go-std/importcfg


FROM python:3.13-slim

# C++ 제출을 컴파일한다. gcc 가 주는 cc 는 rustc 의 링커이기도 하다.
RUN apt-get update && apt-get install -y --no-install-recommends g++ && rm -rf /var/lib/apt/lists/*

# 툴체인은 root 소유로 둔다 — 제출 코드(runner uid)가 다음 요청의 컴파일러·표준 라이브러리를 바꿀 수 없다.
COPY --from=toolchains \
    /opt/go/pkg/tool/linux_amd64/compile /opt/go/pkg/tool/linux_amd64/link /opt/go/pkg/tool/linux_amd64/
COPY --from=toolchains /opt/go-std /opt/go-std
COPY --from=toolchains /opt/rust /opt/rust

WORKDIR /app

COPY requirements.txt /app/executor/requirements.txt
RUN pip install --no-cache-dir -r /app/executor/requirements.txt

# 패키지로 담는다 — WORKDIR 이 sys.path[0] 이라 `executor.main` 으로 import 된다.
COPY . /app/executor/

# 제출 코드는 이 프로세스와 같은 uid 로 돌아 `/proc/1/environ` 을 읽을 수 있다. 이 이미지에
# 시크릿·DB 접속·앱 코드를 넣지 않고, 런타임 서비스 계정에 권한을 주지 않는 이유다.
ENV PYTHONDONTWRITEBYTECODE=1
RUN useradd --create-home --uid 1000 runner
USER runner

EXPOSE 8080

# uvicorn 은 127.0.0.1 이 보낸 X-Forwarded-For 를 믿는다. 끄지 않으면 제출 코드가 접속 주소를 속인다.
CMD exec python -m uvicorn executor.main:application --host 0.0.0.0 --port ${PORT:-8080} --no-proxy-headers
