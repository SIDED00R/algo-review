# AGENTS.md

이 레포에서 일하는 코딩 에이전트와 사람이 함께 따르는 규칙이다. 기능과 설정은 [README.md](README.md),
파일별 책임·호출 관계·보안 경계·함정은 [ARCHITECTURE.md](ARCHITECTURE.md) 가 정본이다.

## 하지 말 것

- 앱 프로세스 안에서 제출 코드를 실행하지 않는다. `/api/execute` 는 실행 서비스로만 넘긴다.
- `.env` 와 시크릿 값을 커밋하지 않고, 응답·로그·예외 메시지에 싣지 않는다. 요청 URL 에 키가 들어가는 호출
  (Codeforces 서명 요청)의 예외 원문도 응답에 넣지 않는다.
- 로그인 게이트의 공개 경로를 넓히지 않는다. 접두어 하나를 더하면 그 아래가 모두 로그인 없이 열린다.
- Claude 호출(`llm/claude_client.py`)에 도구를 주지 않는다. 프롬프트에 외부 문제 본문과 사용자 코드가 실린다.
- 값을 문자열로 SQL 에 끼우지 않는다. 쿼리는 ORM 이나 바인딩 파라미터로 만든다.
- 화면에 넣는 외부 텍스트(문제 제목, 리뷰, 본문)는 `escapeHtml` 이나 `sanitizeHtml` 을 거치거나 `textContent` 로 넣는다.
- 배포된 마이그레이션의 `revision`·`down_revision` 과 동작을 바꾸지 않는다. 스키마 변경은 새 리비전으로 하고,
  인스턴스 둘이 동시에 올릴 수 있으니 이미 있는지 확인하고 만든다.

## 구조

- FastAPI 앱(`server.py`)과 빌드 단계 없는 바닐라 JS 화면(`static/`)이 한 컨테이너로 Cloud Run 에 뜬다.
- 라우터는 `routes/`, 외부 API 클라이언트는 `clients/`, DB 는 `db/`(SQLAlchemy 2.0 ORM)와 `migrations/`(Alembic).
- LLM 호출은 `llm/`, 추천·문제 목록 같은 나머지 로직은 `services/`, 어디서나 쓰는 표와 이름은 `definitions/`.
- 제출 코드 실행은 앱이 하지 않고 실행 전용 서비스 `executor/` 로 위임한다(ARCHITECTURE.md 보안 경계 1·10번).
- 운영 앱은 `login_gate.py` 가 허용한 구글 계정만 들인다. 로그인 없이 열리는 경로는 `_PUBLIC_PATHS`·`_PUBLIC_PREFIXES` 뿐이다.
- `static/js/*.js` 는 모듈이 아니라 `index.html` 이 차례로 읽는 일반 script 라 전역 이름을 나눠 쓴다.
  다른 파일이 쓰는 이름은 `eslint.config.mjs` 의 `SHARED_NAMES_BY_FILE` 에 적는다.

## 실행

설치와 환경변수는 README 「로컬 실행」을 따른다. 서버는 레포 루트에서 띄운다.

```bash
python -m uvicorn server:application --reload --port 8080
```

## 검사

커밋 전에 아래가 모두 통과해야 한다. CI(`.github/workflows/deploy.yml`)도 같은 것을 돌리고, 테스트는 PostgreSQL 로 한 번 더 돌린다.

```bash
pytest
ruff check .
ruff format --check .
python scripts/check_js.py
npm ci && npm run lint
npm test
```

- 테스트는 기본으로 임시 SQLite 를 쓴다. `tests/conftest.py` 는 테스트 DB 가 아닌 곳을 가리키면 멈춘다.
- JS 테스트(`tests/js`)는 저장본, 저장소, 가져온 기록을 덮어쓰거나 지우는 경로와 예제 판정만 화면 요소 대역으로 실행한다. 화면을 바꿨으면 서버를 띄우고 브라우저에서 눌러 보고 콘솔 오류가 없는지 본다.
