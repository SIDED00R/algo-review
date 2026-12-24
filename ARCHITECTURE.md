# Architecture

## 레이어 다이어그램

```
┌─────────────────────────────────────────────────────────────────┐
│  Browser (static/js/*.js)                                       │
│  editor · safe-html · time-format · local-storage · ui-controls │
│  api-requests · application-metadata · problem-display · theme  │
│  language-detection · dropdown · github · tabs · finder         │
│  home · problems · recommend · recommend-feedback               │
│  saved-problems · statistics · tier-chart · chart-canvas        │
│  solved-charts · activity-calendar                              │
│  history · review-modal · review-detail · problem-marks         │
│  code-diff · language-solutions · report · load-submission      │
│  review · review-rounds · review-draft · review-samples         │
│  problem-modal · viewer-samples · problem-panels · problem-ask  │
│  problem-hint · solve-timer · viewer-draft · leetcode-judge     │
│  pane-splitter · modal-accessibility · scratchpad               │
│  import-history · import-sources · import-github                │
│  import-codeforces · import-leetcode                            │
└────────────────────────┬────────────────────────────────────────┘
                         │ HTTP (fetch)
┌────────────────────────▼────────────────────────────────────────┐
│  FastAPI Routes (routes/)                                       │
│  github_connection · review · pending_review · rereview         │
│  github_push · problem_codeforces · problem_leetcode · execute  │
│  recommend · problems · history · solved · statistics · report  │
│  drafts · problem_lookup · import_github · import_codeforces    │
│  import_leetcode · leetcode_judge · problem_ask · google_login  │
│  problem_boj · language_solutions · saved_problems              │
│  problem_marks · problem_hint · problem_samples · import_sources│
│  similar_weaknesses                                             │
└────────┬───────────────────────────────┬───────────────────────┘
         │                               │
┌────────▼────────┐             ┌────────▼─────────────────────────┐
│  services/      │             │  External Clients (clients/)      │
│  recommender    │             │  solved_ac · codeforces           │
│  problem_catalog│             │  codeforces_problem · leetcode    │
│  problem_query  │             │  leetcode_judge · github          │
│  repeat_schedule│             │  errors 등                        │
│  solution_readme│             └──────────────┬────────────────────┘
│  markdown_escape│                            │
├─────────────────┤                            │
│  llm/           │                            │
│  code_review    │                            │
│cumulative_report│                            │
│  statement_     │                            │
│    translator   │                            │
│  problem_tutor  │                            │
│  similar_       │                            │
│    weaknesses   │                            │
│  claude_gate    │                            │
│  claude_client  │                            │
│  llm_client     │                            │
└────────┬────────┘                            │
         │                                     │ HTTP
┌────────▼────────────────────┐       ┌────────▼─────────────────────────┐
│  DB Layer (db/) — SQLAlchemy │       │  External APIs                   │
│  tables · connection         │       │  solved.ac · Codeforces · Google │
│  reviews · reviewed_problems │       │  LeetCode · GitHub · OpenAI      │
│  tag_statistics · weaknesses │       │  Claude (Agent SDK -> CLI)       │
│  tier_history · solved       │       └──────────────────────────────────┘
│  problems · github_settings  │
│  migrate · normalize         │
│  paging · cache 등           │
└────────┬────────────────────┘
         │   (여러 레이어가 함께 쓰는 순수 값은 definitions/ — 다른 폴더를 import 하지 않아
         │    어느 쪽에서도 참조)
         │
┌────────▼──────────────────────┐
│  SQLite / PostgreSQL          │   (스키마: Alembic 마이그레이션)
└───────────────────────────────┘

┌───────────────────────────────────────────────────────────────────┐
│  services/problem_catalog.py — 문제 목록을 DB(problems)에 모은다    │
│  처음 한 번은 CLI, 그 뒤 앱을 열 때 일주일 지난 사이트만 확인       │
└───────────────────────────────────────────────────────────────────┘

┌───────────────────────────────────────────────────────────────────┐
│  executor/ — 별도 Cloud Run 서비스 (algo-executor)                 │
│  routes/execute.py 가 ID 토큰을 붙여 POST /run 으로 위임한다        │
│  main.py: HTTP 경계 · runner.py: 자식 프로세스 실행 + 자원 상한     │
│  앱 코드·DB·시크릿 없음 / 권한 0 SA / 외부 통신 차단                │
└───────────────────────────────────────────────────────────────────┘
```

---

## 파일 책임 목록

### 서버 진입점
| 파일 | 단일 책임 |
|------|----------|
| `server.py` | FastAPI 앱 초기화, 미들웨어·라우터 등록, `manage_lifespan` 으로 DB 마이그레이션, `GET /`(index.html 서빙 + `__V__` 자산 캐시 버전 치환 + `__APPLICATION_METADATA__` 에 화면용 표 주입), `GET /health`, 전역 예외 핸들러 |
| `application_metadata.py` | 화면이 쓰는 선택지·등급표를 서버 원본에서 만든다(`build_application_metadata`) — 플랫폼 목록·난이도 선택지와 그룹(백준 티어·CF 등급·LeetCode 난이도)·공통 태그·추천 분야와 반응·리뷰/실행 언어와 에디터 모드·가져오기 개수·페이지 크기·정렬·풀이 여부·효율 판정. 화면(HTML·JS)은 이 목록을 다시 적지 않는다 |
| `config.py` | 모든 환경변수를 읽는 중앙 설정(pydantic-settings) — DB URL + OpenAI/GitHub/CF/LeetCode 세션/CORS 등 |
| `login_gate.py` | 로그인 게이트 — `LoginGateMiddleware` 가 운영 요청의 세션 쿠키(서명·만료·허용 이메일)를 확인해 미로그인이면 `/` 는 `APPLICATION_URL` 의 로그인 주소로 보내고(Cloud Run 주소가 둘이라 state 쿠키 호스트를 콜백 호스트에 맞춘다) 나머지는 401. 세션 쿠키 발급(`make_session`)·검증(`get_session_email`)·빠진 로그인 설정 목록(`list_missing_login_settings` — 로그인 흐름 라우트도 같은 기준으로 503). 예외 경로·설정 누락은 보안 경계 15번 |
| `timestamps.py` | 저장 시각의 단일 규약 — 항상 오프셋 있는 UTC 로 저장(`get_utc_now_iso`), 읽을 때 오프셋 없는 값은 UTC 로 해석(`parse_stored`) |

### LLM 레이어 (`llm/`)
| 파일 | 단일 책임 |
|------|----------|
| `llm/code_review.py` | 제출 코드 분석(`analyze_code`) + 응답 파싱(`parse_review_json` — 본문 전체를 감싼 코드 펜스는 벗긴다)·정규화(`normalize_review_result`). 제출 언어가 SQL 이면 쿼리 리뷰 프롬프트를 쓴다(JSON 키는 동일). `claude_gate` 의 답을 먼저 쓰고, 없거나 JSON 객체로 못 읽으면 `llm_client` |
| `llm/cumulative_report.py` | 종합 리포트 생성(`get_cumulative_analysis`) — 태그 통계·최근 풀이·유형별로 묶은 개선할 점을 프롬프트 하나로 만든다. `claude_gate` 의 답을 먼저 쓰고, 없으면 `llm_client` |
| `llm/statement_translator.py` | 문제 본문 한국어 번역(출처·HTML 보존 여부는 호출자가 지정)과 외국어 본문 판정(`is_foreign_statement`·`has_prose` — 수식·코드·숫자·변수 이름은 글로 치지 않는다). `latex=True`(백준)는 수식·그림·코드를 `⟦N⟧` 표시로 바꿔 보내고 받은 뒤 원문으로 되돌리며, 하나라도 사라졌으면 실패로 올린다. `claude_gate` 의 답을 먼저 쓰고, 없으면 `llm_client` — CF 뷰어는 한 요청에 섹션 4개를 동시 번역한다 |
| `llm/problem_tutor.py` | 문제 질문 답변(`answer_question`)과 단계별 힌트(`write_hint`, 단계와 단계마다 허락한 범위는 `HINT_STEPS`) — 뷰어가 보낸 본문·질문·(선택) 코드·앞선 문답으로 프롬프트를 조립하고, `claude_gate` 답을 먼저 쓰고 없으면 `llm_client`. 질문은 (답, 답한 모델 표시 이름)을 돌려준다 |
| `llm/similar_weaknesses.py` | 다른 문제에서 받은 비슷한 지적 찾기 — '개선할 점' 문장을 임베딩해 DB 에 두고 코사인 거리로 가른다(가독성 지적은 뺀다). 회차를 볼 때 벡터가 없는 회차를 한 요청 분량(25문장)씩 함께 채우므로, 한도에 걸려 빠진 것도 다음에 채워진다. 실패해도 저장된 벡터만으로 찾는다. `OPENAI_EMBEDDING_MODEL` 이 비면 찾지 않는다 |
| `llm/claude_gate.py` | LLM 제공자 선택 — 토큰이 있으면 요청자를 가리지 않고 `claude_client` 로 답을 받고, 아니거나 어떤 이유로든 실패하면 None(호출부가 `llm_client` 로 진행). 실패 사유는 warning 로그로만 남긴다 |
| `llm/claude_client.py` | Claude 구독 원샷 호출 — Claude Agent SDK 가 CLI 를 띄워 답 한 덩어리를 받는다. 도구 0개(빈 `--tools`)·프롬프트 글자 그대로(`verbatim_prompts` — `@<경로>` 파일 펼치기 끔)·설정 파일/MCP 미사용·1턴·세션 미저장. 호출마다 CLI 프로세스가 떠서 동시 호출을 2개로 묶고, 30초 안에 자리가 안 나거나 120초 안에 답이 없으면 `ClaudeUnavailableError` |
| `llm/llm_client.py` | OpenAI 호환 클라이언트 싱글턴 + 응답 가드 — LLM 과 임베딩을 부르는 `llm/` 모듈이 공유한다. 호출마다 클라이언트를 만들면 httpx 커넥션 풀과 TLS 핸드셰이크를 매번 버리고, `max_retries` 를 안 박으면 실효 상한이 3×timeout + 백오프가 된다 |

### 서비스 레이어 (`services/`)
| 파일 | 단일 책임 |
|------|----------|
| `services/problem_catalog.py` | 세 사이트의 문제 목록을 DB(`problems`)에 모은다. 처음 한 번은 CLI(`python -m services.problem_catalog`)로 전부 읽고, 그 뒤에는 앱을 열 때 `update_due_catalogs` 가 확인한 지 일주일이 지난 사이트만 읽는다. 백준은 저장된 가장 큰 번호에서 250번 앞부터 50문제씩 번호순으로 읽어(앱에서는 한 번에 40쪽) 뒤늦게 붙은 난이도·태그를 채우고 새 문제를 더한다. Codeforces·LeetCode 는 목록 전체를 읽는다. 읽는 중이거나 실패한 사이트는 10분 뒤에 다시 확인한다 |
| `services/problem_query.py` | 찾기 창과 문제 화면의 검색어를 사이트·난이도 범위·낱말로 나눈다(`parse_problem_query` — '골드 dp', 'g3 최단', 'codeforces 1400') |
| `services/repeat_schedule.py` | 복습할 문제 고르기(`list_due_repeats`) — 리뷰에 낸 날부터 1일·7일·30일 뒤. 다시 볼 날 전에 또 푼 것은 복습으로 치지 않고 그날부터 다시 센다. 30일 넘게 밀린 문제는 알리지 않는다. 날짜는 보는 사람의 시간대로 센다 |
| `services/solution_readme.py` | 풀이 저장소에 올리는 문제별 README 본문(`build_readme`) — 문제 설명 섹션, 리뷰 섹션, 제출 일자(KST) |
| `services/markdown_escape.py` | GitHub README 의 리뷰 텍스트에서 물결표 한 개(`~`)를 `\~` 로 이스케이프(`escape_single_tildes`) — GFM 은 `1~2, 3~4` 의 `2, 3` 을 취소선으로 그린다. 펜스 코드 블록(목록·인용 안 포함)·한 줄 안의 인라인 코드·URL·`~~` 는 그대로(줄 단위 판정이라 4칸 들여쓴 코드 블록과 줄을 넘는 인라인 코드는 예외). 앱 화면은 `safe-html.js` 의 `renderMarkdown` 이 marked 의 취소선 토크나이저를 `~~` 에만 쓰게 해 한 개짜리를 물결표 그대로 그린다 |
| `services/recommender.py` | 취약 태그 기반 문제 추천 알고리즘. 후보는 플랫폼별 핵심 태그(`CORE_TAGS`)뿐이고 안 푼 핵심 태그도 넣는다. 점수는 수준 근처 풀이 수(백준은 평균 티어 −3 이상, `near_count`)·비효율 비율·경과일. 문제는 DB 의 문제 목록에서 안 푼 것을 많이 푼 순으로 읽어 고르며, 안 푼 문제가 없는 태그는 건너뛰어 3개 태그를 채운다(최대 6개 시도). 범위는 자동(BOJ 평균 −1~+5 / CF −100~+500 / LC 같은 난이도~Hard)이거나 사용자 범위를 절반으로 나눈 것(아래 절반 1문제·위 절반 2문제). 분야를 직접 고르면(`build_chosen_tag_candidate`) 그 태그 하나에서 같은 수의 문제를 고른다. 추천에 남긴 반응(`FEEDBACKS`)은 그 문제를 다시 추천하지 않게 하고, 최근 난이도 평가 10개(`DIFFICULTY_RATINGS`, '적당함' 포함)의 '쉬움 − 어려움' 만큼(최대 3단계, LeetCode 는 둘에 한 단계) 자동 범위를 옮긴다(`count_level_shift`·`shift_average`). 태그마다 추천 이유 한 줄(`reason`) |

### 정의 (`definitions/`)
여러 레이어가 함께 쓰는 순수 값이다. 다른 폴더를 import 하지 않는다. `clients` 에 두면 `import db` 만 해도
`requests`·`bs4` 가 함께 로드되는 레이어 역의존이 생긴다.

| 파일 | 단일 책임 |
|------|----------|
| `definitions/platforms.py` | 플랫폼 화이트리스트와 이름(`PLATFORM_LABELS`, 화면·LLM 프롬프트 공용), `normalize_platform()`, `build_unsupported_platform_error()` |
| `definitions/difficulty_levels.py` | 티어 그룹(`TIER_GROUPS`), 저장·대조에 쓰는 이름 `TIER_NAMES`("Gold IV")와 화면 이름 `TIER_LABELS`("골드 IV"), CF 등급(`CODEFORCES_RANKS`), LeetCode 난이도 라벨(`get_leetcode_difficulty_label`), 고를 수 있는 난이도 끝값(`LEVEL_LIMITS`)과 범위 검증(`check_level_range`) |
| `definitions/programming_languages.py` | 리뷰·실행 언어(`REVIEW_LANGUAGES`·`RUN_LANGUAGES`) |
| `definitions/review_efficiency.py` | 효율 판정 값과 이름(`EFFICIENCY_LABELS`, 화면·README 공용), 리뷰 대기 마커(`PENDING_EFFICIENCY`) |
| `definitions/problem_tags.py` | 추천이 쓰는 사이트별 핵심 태그(`CORE_TAGS`), 사이트마다 태그 키가 다른 같은 분야를 묶은 공통 태그(`COMMON_TAGS`), 고른 태그를 사이트별 키로 바꾸는 `resolve_tag_keys`. 사이트를 고르면 그 사이트의 핵심 태그도 받는다 |
| `definitions/weakness_types.py` | 리뷰의 '개선할 점' 문장을 낱말로 유형(정확성·경계 조건·시간 복잡도 등)에 나눠 반복되는 약점을 문제 수로 센다. AI 를 부르지 않는다. 약점이 없다고 적은 문장은 빼고, 어디에도 안 맞으면 '기타'. `is_mistake` 는 그중 가독성 지적이 아닌 문장을 가른다 |

### 실행 전용 서비스 (`executor/`)
앱과 **다른 Cloud Run 서비스**로 배포한다(`--source executor`). 앱 모듈을 import 하지 않는다 —
이미지에 앱 코드가 들어가지 않기 때문이다. 앱도 어떤 환경에서든 `runner` 를 import 하지 않는다 —
`EXECUTOR_URL` 이 없으면 `/api/execute` 는 403 이고, 있으면 메타데이터 서버의 ID 토큰을 붙여 위임한다.

| 파일 | 단일 책임 |
|------|----------|
| `executor/main.py` | HTTP 경계(`POST /run`, `GET /health`)와 요청 상한 재검증 — 호출자를 믿지 않는다. 요청은 한 번에 하나만 실행하고, 컨테이너 안에서 온 요청은 거절한다 |
| `executor/runner.py` | 자식 프로세스 실행(Python/C++/Go/Rust)과 자원 상한(출력·stdin·시간·프로세스 그룹 종료·남은 프로세스 종료). 응답은 `{stdout, stderr, exit_code, elapsed_milliseconds}` — 시간 초과·실행 환경 없음은 `exit_code -1` + stderr 의 `[…]` 마커, 컴파일 실패는 컴파일러 returncode + `stage: "compile"`. Go·Rust 툴체인은 이미지(`executor/Dockerfile`)가 버전·체크섬을 고정해 `/opt` 에 둔다 |

### DB 레이어 (`db/`)
SQLAlchemy 2.0 ORM 을 쓴다. SQLite(로컬) ↔ PostgreSQL(운영) 은 접속 URL 만 다르고
쿼리 코드는 단일 경로다(수동 방언 분기 없음). 스키마는 Alembic 으로 버전 관리한다.
벡터 거리는 PostgreSQL 의 pgvector 가 주는 `cosine_distance` 를 쓰고, SQLite 에는 같은 이름의 함수를 연결할 때 등록한다.

| 파일 | 단일 책임 |
|------|----------|
| `db/tables.py` | ORM 모델 16개(Review·WeaknessEmbedding·TagStatistic·SolvedHistory·GithubSetting·ApiCache·CodeDraft·LanguageSolution·Report·SavedProblem·RecommendationFeedback·ProblemMark·ProblemHint·ImportSource·Problem·ProblemCatalog) + 인덱스. `reviews.problem_statement` 는 불러오기로 폼을 복원할 때 쓰는, 사용자가 붙여 넣은 원문이다. `solved_at` 은 원래 사이트에서 푼 시각이고 모르면 빈 문자열이다(백준은 가져온 저장소에 날짜가 없어 늘 비어 있다) |
| `db/connection.py` | 지연 엔진 싱글턴(`get_engine`)·세션 컨텍스트(`open_session`)·`dispose_engine`. SQLite 연결마다 `cosine_distance` 함수를 등록한다 |
| `db/migrate.py` | 프로그래매틱 Alembic `upgrade head` 실행(`run_migrations`) |
| `db/normalize.py` | reviews/solved 행 정규화 공용 헬퍼 (platform·problem_reference·tags·tier_name 폴백) |
| `db/reviews.py` | 리뷰 회차의 저장·갱신과 회차 단위 조회. `save_review` 는 그 문제를 '나중에 풀기' 목록에서도 뺀다 |
| `db/reviewed_problems.py` | 문제 단위로 본 리뷰 기록 — 문제마다 접은 목록과 개수, 한 문제의 모든 회차 |
| `db/tag_statistics.py` | 태그별 판정 집계 — BOJ 는 증분으로 채우고 주기적으로 다시 계산하는 `tag_statistics` 표를, 그 밖은 리뷰를 직접 센다 |
| `db/tier_history.py` | 리뷰한 문제의 난이도 — 최근 평균(`get_average_tier`·`get_average_codeforces_rating`)과 성장 곡선(`get_tier_history`) |
| `db/weaknesses.py` | 반복되는 약점에 쓰는 '개선할 점'(`get_weaknesses`)과 추천이 쓰는 태그별 취약도(`get_tag_weakness_data`) |
| `db/weakness_embeddings.py` | weakness_embeddings 테이블 — '개선할 점' 문장의 벡터 저장과 가까운 지난 문장 찾기(같은 문제의 다른 회차와 나중 회차는 뺀다). 문장은 reviews 에만 두고 배열 순번으로 가리킨다 |
| `db/solved.py` | solved_history 테이블 CRUD. `fill_missing_solved_values` 는 이미 가져온 행의 빈 푼 시각과 빈 코드만 채우고 있는 값은 덮지 않는다 |
| `db/problems.py` | problems·problem_catalogs 테이블 — 문제 목록 저장(없는 문제는 더하고 있는 문제는 바뀐 값만 고친다), 조건 검색(`search_problems` — 많이 푼 순이되 사이트를 번갈아 놓는다)·무작위 뽑기·번호 조회·추천 후보, 사이트마다 다음 확인 시각을 한 UPDATE 로 선점하는 `claim_problem_catalog` |
| `db/solve_statistics.py` | 푼 문제 집계 — reviews 와 solved_history 를 합쳐 문제마다 난이도와 처음 푼 시각 하나(`get_solved_levels`) |
| `db/saved_problems.py` | saved_problems 테이블 CRUD — '나중에 풀기'로 담은 문제 |
| `db/problem_marks.py` | problem_marks 테이블 CRUD — 문제마다 한 행인 메모·즐겨찾기·복습 기록. `get_study_times` 는 복습 계산에 쓰는 문제별 공부한 시각(모든 회차의 제출 + 복습 기록) |
| `db/problem_hints.py` | problem_hints 테이블 CRUD — 받은 단계별 힌트. 같은 단계를 AI 에 다시 묻지 않게 한다 |
| `db/recommendation_feedback.py` | recommendation_feedback 테이블 CRUD — 추천받은 문제에 남긴 반응 |
| `db/reports.py` | reports 테이블 CRUD — 만든 종합 리포트와 그때의 약한 분야 |
| `db/import_sources.py` | import_sources 테이블 CRUD — 자동으로 가져올 계정(플랫폼마다 하나). 키·토큰은 담지 않는다. `claim_import_source` 가 마지막 시도 시각 확인과 갱신을 한 UPDATE 로 묶는다 |
| `db/github_settings.py` | github_settings 테이블 CRUD |
| `db/cache.py` | api_cache 테이블 CRUD — 외부 API 파생 페이로드 TTL 캐시 (`get_cache`/`get_stale_cache`/`set_cache`) |
| `db/drafts.py` | code_drafts 테이블 CRUD — 에디터 임시 저장본. 키 하나가 에디터 자리 하나다(문제 뷰어 `{platform}:{reference}`, 언어별 풀이 모드 `{platform}:{reference}:{language}`, 코드 리뷰 탭 `review`). 빈 코드는 저장하지 않고 행을 지운다. `problem_input` 은 코드 리뷰 탭에 입력해 둔 플랫폼과 문제 번호다. `get_unfinished_drafts` 는 저장 뒤에 리뷰나 같은 언어의 풀이가 생긴 저장본을 빼고 돌려준다 |
| `db/language_solutions.py` | language_solutions 테이블 CRUD — 리뷰한 문제를 다른 언어로 다시 푼 풀이. 문제·언어(실행 언어 값)마다 한 행이고 다시 저장하면 코드와 `updated_at` 만 바뀐다(`created_at` 은 첫 저장 시각) |
| `db/__init__.py` | 패키지 외부(라우터·서비스)에서 사용하는 함수 re-export |
| `db/paging.py` | 목록 API 페이지네이션 경계(`clamp_paging_bounds`, 상한 100)와 검색 술어(`build_search_filter`) — 리뷰 기록·가져온 기록 공용 |
| `migrations/` | Alembic 환경(`env.py`) + 리비전(`versions/`) |

### 외부 클라이언트 레이어 (`clients/`)
| 파일 | 단일 책임 |
|------|----------|
| `clients/solved_ac.py` | solved.ac API v4(모든 요청에 `x-client-id`·`x-client-secret` — `SOLVED_AC_CLIENT_ID`/`SECRET`), BOJ 스크래핑. 문제의 태그는 key 만 오므로 이름은 `/tags` 목록에서 붙이고, 묶음 조회는 검색 `id:A\|id:B…` 8개씩(사용자 토큰 없는 검색의 항 수 상한), 문제 목록 읽기(`list_boj_problems_after`)는 `oj:boj` 로 다른 OJ 문제를 거른다. `TIER_NAMES` 의 정본은 `definitions/difficulty_levels.py` 다. `get_boj_problem_sections()` 는 실패 시 `None` — CF 쌍둥이 함수와 같은 계약이다 |
| `clients/boj_problem.py` | 백준 문제 페이지 요청(`fetch_boj_soup`, 404 는 `ProblemNotFoundError`)과 뷰어용 추출(`scrape_boj_problem` — 제목·시간/메모리 제한·섹션 HTML(그림·링크 절대 URL)·텍스트판(첨자는 `2^{31}`)·예제). `clients/solved_ac.py` 의 본문 수집도 페이지 요청·텍스트판(`get_section_text`)·예제·스페셜 저지 표시를 같이 쓴다 |
| `clients/codeforces.py` | Codeforces API — 문제 메타와 목록, 유저 정보와 제출 |
| `clients/codeforces_problem.py` | Codeforces 문제 페이지 수집 — 제목·제한·본문·예제를 긁고 수식을 화면(KaTeX)과 README 가 쓰는 모양으로 바꾼다(`convert_tex_markers_to_markdown`) |
| `clients/leetcode.py` | LeetCode 공개 GraphQL(문제 목록·본문) + 세션 쿠키로 내 제출 코드. 문제 식별자는 titleSlug, 번호는 스냅샷으로 대응. 스냅샷은 요청이 수십 번 필요해 `api_cache` 에 하루 저장한다 |
| `clients/problem_snapshot.py` | 프로세스에 한 번 받아 두는 문제 목록(`ProblemSnapshot` — 동시에 온 첫 조회를 합치고, 갱신은 10분에 한 번 받기에 성공했을 때만 교체). Codeforces·LeetCode 가 공유 |
| `clients/github.py` | GitHub OAuth, 파일 push, BaekjoonHub import, 저장소 트리 조회(`fetch_repository_tree`) |
| `clients/leetcode_judge.py` | LeetCode 채점기 클라이언트 — 예제 실행(`interpret_solution`)·제출(`submit`)·결과 폴링(`/submissions/detail/{id}/check/`). 자격증명은 `api_cache`(`leetcode:judge-session:v1`, 갱신 저장값) → 설정(`LEETCODE_SESSION`·`LEETCODE_CSRF_TOKEN`) 순으로 시도하고(DB 를 못 읽으면 설정값만), 응답 쿠키(`resp.cookies`)로 갱신된 세션을 저장한다(슬라이딩 2주, 저장 실패는 경고만). `split_example_cases` 는 `exampleTestcases` 를 `metaData.params` 개수로(Database 문제는 한 줄에 하나) 케이스별로 나눈다. `run_examples` 는 채점기 판정 수(`compare_result`)가 보낸 케이스 수와 다르면 전체를 실패로 표시한다. 세션 만료 `LeetCodeSessionError`(→ 401) · Cloudflare 챌린지(→ 502, 자격증명 폴백 없음) · 접수 뒤 폴링 실패는 제출 기록 URL 을 담아 502. 쿠키 값은 예외·로그에 싣지 않는다 |
| `clients/problem_urls.py` · `clients/file_extensions.py` · `clients/http_headers.py` · `clients/errors.py` | `get_problem_url()`(`problem_urls`), 파일 확장자 매핑(`get_file_extension` — SQL 계열은 `.sql`, `file_extensions`), 브라우저 UA 단일 출처(`BROWSER_USER_AGENT` — solved.ac·CF·LeetCode 헤더가 공유, `http_headers`), 예외 두 종(`errors`) — `UpstreamUnavailableError`(외부 서비스 **도달 실패**를 입력 오류와 구분; `ValueError` 를 상속해 기존 핸들러를 깨지 않는다) · `ProblemNotFoundError`(형식은 맞지만 없는 문제 → 404) |
| `clients/__init__.py` | 패키지 외부(라우터·서비스)에서 사용하는 함수 re-export |

### API 라우터 (`routes/`)
| 파일 | 엔드포인트 | 단일 책임 |
|------|-----------|----------|
| `routes/github_connection.py` | `/auth/github/*` | GitHub OAuth 인증 흐름 |
| `routes/google_login.py` | `GET /auth/google`, `GET /auth/google/callback` | 구글 로그인 흐름 — 구글로 보내고, 콜백에서 state·ID 토큰·이메일 인증·허용 목록을 확인한 뒤 세션 쿠키를 심어 `/` 로 보낸다. 인가 URL·state·토큰 교환·ID 토큰 검증은 Authlib 이 하고, `add_login_state_cookie` 가 그 state 를 담는 쿠키(`google_oauth_state`, 10분)를 앱에 붙인다. 실패는 짧은 HTML 안내(400·403·502), 설정 없음 503 |
| `routes/review.py` | `POST /api/review` | AI 코드 리뷰 생성 |
| `routes/pending_review.py` | `POST /api/review/pending` | LLM 없이 코드+문제 정보만 push 하고 '리뷰 대기'로 기록 |
| `routes/rereview.py` | `POST /api/rereview/{platform}/{reference}` | 대기 행을 AI 리뷰로 채우고(회차 증가 없음) README 갱신 |
| `routes/github_push.py` | `POST /api/push-review` | GitHub 저장소에 코드+README push (최신 리뷰 내용 포함) |
| `routes/problem_resolve.py` | — | 문제 식별자 → 문제 메타/본문 해석 (review·pending·rereview 공용). `is_scrape_failure()` 로 수집 실패 문자열을 걸러 LLM 프롬프트에 들어가지 않게 한다 |
| `routes/problem_codeforces.py` | `GET /api/problem/codeforces/{problem_reference}` | CF 문제 조회 라우트 (스크래핑 + 번역) |
| `routes/problem_leetcode.py` | `GET /api/problem/leetcode/{slug}` | LeetCode 문제 조회 라우트 — 본문 HTML 을 태그 보존 번역. `samples`(공식 예제 입력만)와 `judge: "leetcode"`, `code_snippets`(뷰어 언어별 공식 코드 스텁), `statement_text_ko`(번역 본문의 텍스트판 — GitHub README 본문. 없으면 push 가 영문 원문을 긁어 넣는다)를 함께 준다. 유료 문제는 본문 없이 |
| `routes/problem_boj.py` | `GET /api/problem/boj/{번호}` | 백준 문제 조회 라우트 — 외국어 본문만 섹션별로 번역한다(글이 없는 섹션과 예제는 번역하지 않는다. 다 번역하지 못했으면 `translation_failed`). `statement_sections_html`(화면이 DOMPurify 로 정화해 그리는 HTML)과 `statement_sections_ko`(같은 섹션의 텍스트판 — 질문 칸 문맥·GitHub README 본문), 키는 `statement`·`input`·`output`·`limit`·`hint`. `samples` 는 이 앱의 실행기로 채점한다. 숫자 아닌 번호 400, 없는 문제 404, 상류 502 |
| `routes/problem_lookup.py` | `GET /api/problem/lookup?platform=&reference=` | 문제 번호·slug·URL → 뷰어가 여는 정규 식별자 + 제목·난이도 라벨. DB 의 문제 목록에서 먼저 찾고, 없는 번호만 원래 사이트에 묻는다(CF·LeetCode 는 `resolve_problem_information` 재사용, 백준은 solved.ac 직접 조회, LLM 미사용). 미지원 플랫폼·빈 입력·형식 오류·없는 문제 400, 상류 502 |
| `routes/leetcode_judge.py` | `POST /api/leetcode/run` · `POST /api/leetcode/submit` | 뷰어의 예제 실행·제출을 LeetCode 채점기로 위임. 언어는 `python3`·`cpp`·`golang`·`rust`·`mysql`(뷰어 select 값 = langSlug). 세션 없음·만료 401, 429(프로세스 전역 분당 20회 상한 또는 LeetCode 자체 제한), 상류 502 |
| `routes/problem_cache.py` | — | 문제 뷰어 응답의 캐시 + 같은 문제 동시 요청 병합. 라우터가 `codeforces:{reference}`·`leetcode:{slug}`·`boj:{번호}` 키로 쓴다. 번역까지 끝난 응답은 `api_cache`(`viewer:v1:{키}`)에 90일 저장하고, 번역 실패는 메모리에 60초만 둔다. DB 를 3초 안에 쓰지 못하면 저장본 없이 진행한다. 응답 필드, 본문 파싱, 번역 방식을 바꾸면 `v1` 을 올린다 |
| `routes/statement_translation.py` | — | 뷰어 라우터 공용 `translate_or_keep_original` — 본문 하나를 번역하고, 너무 길거나 실패하면 원문과 실패 표시를 돌려준다 |
| `routes/execute.py` | `POST /api/execute` | Python/C++/Go/Rust 코드 실행을 실행 전용 서비스로 **위임**(`EXECUTOR_URL`) + IP 레이트리밋. `EXECUTOR_URL` 이 없으면 403 — 앱은 어떤 경로로도 직접 실행하지 않는다 |
| `routes/recommend.py` | `GET /api/recommend?platform=&exclude=&tag=&min=&max=`, `POST /api/recommend/feedback`, `DELETE /api/recommend/feedback/{platform}[/{reference}]` | 문제 추천 API 와 추천에 남긴 반응의 저장·취소·초기화. min·max 를 생략하면 평균 난이도와 난이도 반응으로 자동 범위, tag 를 생략하면 약한 순서로 분야를 고른다. 범위 밖·최소>최대·핵심 태그가 아닌 tag 는 400. 빈 결과는 `empty_reason`(`no_history` 태그 달린 기록 없음 / `no_match` 범위 안에 안 푼 문제 없음)과 `error`(문제 목록을 아직 모으지 못함)로 구분한다 |
| `routes/problems.py` | `GET /api/problems?query=&platform=&tag=&min=&max=&status=&page=&per_page=`, `GET /api/problems/random`, `POST /api/problems/update` | 문제 목록 검색(검색어 안의 난이도가 따로 고른 난이도보다 우선), 같은 조건에서 하나 뽑기(없으면 404), 확인할 때가 된 사이트의 새 문제 더하기. 난이도로 거르려면 사이트를 골라야 하고, 범위 밖·모르는 태그·모르는 풀이 여부는 400 |
| `routes/drafts.py` | `GET /api/drafts`, `GET /api/drafts/{key}`, `POST /api/drafts/{key}` | 끝내지 않은 임시 저장본 목록(코드 제외), 에디터 임시 저장본 조회/저장. 없는 저장본은 404 가 아니라 빈 값이다 — 프론트가 '아직 없음' 과 '조회 실패' 를 구분해야 한다 |
| `routes/language_solutions.py` | `GET`·`POST /api/language-solutions/{platform}/{reference}`, `POST /api/language-solutions/{platform}/{reference}/{language}/push` | 언어별 풀이 조회(원래 풀이 언어 포함)·저장(언어당 하나, 덮어쓰기)·저장소에 올리기. 언어는 SQL 전용이 아닌 실행 언어 값만 받고(아니면 400), 빈 코드 저장은 400 이다. 올리기는 리뷰 업로드와 같은 규칙으로 정한 문제 폴더(리뷰를 올린 적 없으면 새로 생긴다)에 그 언어 확장자의 코드 파일 하나만 커밋하고 README 는 건드리지 않는다. 어느 회차든 리뷰와 확장자가 같으면 리뷰한 코드 파일을 덮으므로 409, 저장한 풀이나 리뷰 기록이 없으면 404 |
| `routes/history.py` | `GET /api/reviews/grouped`, `GET /api/reviews/problem/{platform}/{reference}` | 리뷰 기록 조회. 목록은 플랫폼·판정·난이도·태그·즐겨찾기로 거르고, 문제 하나의 응답에는 메모와 즐겨찾기(`mark`)를 함께 싣는다 |
| `routes/similar_weaknesses.py` | `GET /api/reviews/{id}/similar-weaknesses` | 그 회차의 지적 가운데 지난 다른 문제에서도 받은 것(지적마다 문제 수와 가까운 문제 3개). 임베딩에 실패해도 200 이다 |
| `routes/problem_marks.py` | `POST /api/problem-marks/{platform}/{reference}`, `GET /api/repeats?utc_offset_minutes=`, `POST /api/repeats/{platform}/{reference}` | 메모·즐겨찾기 저장(보낸 값만 바꾼다), 오늘까지 복습할 문제, 복습했다고 남기기 |
| `routes/saved_problems.py` | `GET`·`POST /api/saved-problems`, `DELETE /api/saved-problems/{platform}/{reference}` | '나중에 풀기' 목록 |
| `routes/problem_hint.py` | `GET /api/problem/hints/{platform}/{reference}`, `POST /api/problem/hints` | 단계별 힌트. 받은 단계는 저장된 것을 그대로 주고, 앞 단계를 건너뛰면 400 |
| `routes/problem_samples.py` | `GET /api/problem/samples?platform=&reference=` | 공개 예제만. 뷰어 응답이 캐시에 있으면 그 예제를 쓰고, 없으면 본문 번역(AI 호출) 없이 예제만 받는다 |
| `routes/solved.py` | `/api/solved-history/*`, `POST /api/review-imported/*` | 가져온 기록 관리 + AI 리뷰 요청 |
| `routes/statistics.py` | `GET /api/overview`, `GET /api/stats`, `GET /api/tier-history?platform=`, `GET /api/weaknesses?platform=` | 홈 현황, 통계, 난이도 이력, 반복되는 약점 조회. 홈 현황은 제출 시각을 날짜로 묶지 않고 그대로 준다 — 날짜 경계는 보는 사람의 시간대라 화면이 정한다 |
| `routes/report.py` | `GET`·`POST /api/reports?platform=`, `DELETE /api/reports/{id}` | 저장된 종합 리포트 목록(최근 50개), 새로 만들어 저장, 삭제 |
| `routes/import_sources.py` | `GET /api/import-sources`, `DELETE /api/import-sources/{platform}`, `POST /api/import-sources/run` | 자동 가져오기 계정 목록·끄기, 마지막 시도에서 하루가 지난 계정만 가져오기. 등록은 각 가져오기 요청의 `is_automatic` 이 한다. 하나가 실패해도 나머지는 이어서 하고 실패 이유를 계정에 남긴다(예외 원문은 싣지 않는다) |
| `routes/import_github.py` | `POST /api/import-github` | BaekjoonHub 저장소 가져오기 |
| `routes/import_codeforces.py` | `POST /api/import-codeforces` | Codeforces 제출 기록 가져오기 |
| `routes/import_leetcode.py` | `POST /api/import-leetcode` | LeetCode AC 기록 가져오기 — 세션 쿠키(요청 > `.env`)가 있으면 코드까지, 없으면 공개 최근 AC 목록 |
| `routes/problem_ask.py` | `POST /api/problem/ask` | 문제 뷰어 질문 → 답 + 답한 모델 이름. 본문은 뷰어가 이미 받은 번역본을 보내고 서버는 다시 긁지 않는다. 대화는 저장하지 않아 앞선 문답(최대 5개)을 요청마다 받는다. 빈 질문·지원 밖 플랫폼 422 |
| `routes/api_schemas.py` | — | Pydantic 요청/응답 스키마 |
| `routes/repository_upload.py` | — | GitHub push 공용 헬퍼 — 저장 폴더·커밋 메시지 조립, 설정+override 병합, README+코드 번들 push. README 본문은 `services/solution_readme.py` 가 만든다 |
| `routes/request_validation.py` · `routes/upstream_failures.py` · `routes/average_difficulty.py` | — | 요청 검증(`require_platform`·`require_language`·`require_reviewable_code`)·LLM 전제 검사(`require_openai_key`) / 상류 실패 매핑(`build_upstream_failure`·`run_llm`) / 평균 난이도와 화면 이름(`get_average_difficulty` — 기록이 없으면 이름은 빈 문자열) |
| `routes/review_response.py` | — | 리뷰 저장 + ReviewResponse 생성 (review/solved 공용) |
| `routes/rate_limit.py` | — | `RateLimiter` — 요청자별·전체 분당 상한과 키 수 상한. `routes/execute.py` 와 `routes/leetcode_judge.py` 가 쓴다 |

### 프론트엔드 스타일 (`static/css/`)
순수 CSS 9개. 빌드 스텝이 없으므로 `index.html` 의 로드 순서가 곧 캐스케이드 순서다 —
서드파티(CodeMirror·KaTeX) CSS 를 먼저 걸고 앱 CSS 를 뒤에 두어야 오버라이드가 이긴다.

| 파일 | 단일 책임 |
|------|----------|
| `css/tokens.css` | 리셋 + 디자인 토큰. 색·글꼴·크기·간격·선 두께·컴포넌트 치수·시간 값을 전부 여기에만 두고 다른 CSS 와 JS 는 토큰을 불러 쓴다(미디어쿼리 조건만 예외). 글꼴은 SUIT 하나고 코드만 고정폭이다. 강조색(`--accent*`)은 파랑 하나다. 어두운 화면은 `:root[data-theme="dark"]` 에서 같은 이름의 값만 바꾼다. 난이도 색은 글자용(`--tier-*`·`--codeforces-*`·`--leetcode-*`)과 도넛용(`--chart-*`)을 나눈다 — 글자용은 흰 바탕에서 읽히게 어두워 넓은 면에서는 서로 구분되지 않는다 |
| `css/base.css` | 요소 기본값, 전역 `:focus-visible` 링, `prefers-reduced-motion` |
| `css/layout.css` | 화면 틀 — 왼쪽 메뉴(넓으면 펼침, 코드를 쓰는 화면과 중간 폭에서는 아이콘만, 좁으면 위 줄 버튼으로 여는 서랍), 화면 머리줄, 반응형 |
| `css/components.css` | 여러 화면이 함께 쓰는 부품 — 버튼·입력·드롭다운(`.dropdown`)·카드·탭·표·난이도(육각형 `.hexagon` 과 표 칸 `.tier-badge`)·태그·알림·스피너·코드블록·쪽 번호·리뷰 결과 |
| `css/home.css` | 홈 — 오늘 풀 문제, 사이트 카드, 제출 달력(칸 색은 tokens.css 의 `--activity-*`) |
| `css/pages.css` | 화면 하나에서만 쓰는 모양 — 추천, 기록, 통계, 리포트, 가져오기 |
| `css/workspace.css` | 코드를 쓰는 화면 — 문제 풀이 창과 코드 리뷰의 머리줄, 좌우·상하 분할과 손잡이, CodeMirror 오버라이드 |
| `css/surfaces.css` | 화면 위에 뜨는 것 — 기록 창, 찾기 창, 에디터 자동완성 |
| `css/scratchpad.css` | 연습장 — 떠 있는 창(위치는 JS, 크기는 `resize: both`, 상한은 뷰포트), 에디터·결과 높이 배분 |

아이콘은 `static/icons.svg` 한 파일의 심볼을 `buildIconHtml`(`ui-controls.js`)이나 `<use>` 로 불러 쓴다.

### 프론트엔드 (`static/js/`)
| 파일 | 단일 책임 |
|------|----------|
| `application-metadata.js` | 서버가 페이지에 실은 표(`APPLICATION_METADATA`, `application_metadata.py`)를 읽고 선택칸을 채운다 — `data-options` 선택칸(`fillDataOptions`·`fillSelect`), `data-platform-toggle` 플랫폼 버튼(`renderPlatformToggle`), 난이도·그룹 조회(`getLevels`·`findLevelGroup`). 마크업·JS 에 선택지를 적지 않는다 |
| `dropdown.js` | 공용 드롭다운 — 문서의 모든 `select`(나중에 그려지는 것 포함)를 누르면 트리거 바로 아래에 같은 폭으로 붙어 펼쳐지는 목록(WAI-ARIA select-only combobox)으로 바꾼다. 내용 폭으로 놓인 트리거는 가장 긴 선택지보다 좁아지지 않는다. `select` 는 숨긴 채 값의 원본으로 남아 다른 JS 는 `value`·`change`·`fillSelect`·`disabled` 를 그대로 쓴다 |
| `problem-display.js` | 플랫폼 표(`PLATFORMS`·`getPlatformSpecification`: 입력 규약·URL·난이도 클래스·뷰어 주소를 한 곳에, 이름·난이도 구간은 `APPLICATION_METADATA`)와 문제 표시 함수(난이도 육각형 `buildHexagonHtml`·표 칸 `buildLevelBadgeHtml`, 문제 이름·URL, 효율 판정 이름) |
| `safe-html.js` · `api-requests.js` · `ui-controls.js` · `time-format.js` · `local-storage.js` · `language-detection.js` | 공통 유틸 — HTML 이스케이프·정화·마크다운·수식(escapeHtml, sanitizeHtml, renderMarkdown, renderTextMath) / fetch 골격·목록 쿼리(fetchJsonOk, buildListQuery) / 아이콘·로딩·오류·페이저·CSS 픽셀(buildIconHtml, setLoading, showError, renderPager, readCssPixels) / 시각 표시 / localStorage 읽기·쓰기 / 언어 추정(detectLanguage) |
| `editor.js` | CodeMirror 에디터 초기화 및 관리 — 언어별 모드는 `APPLICATION_METADATA` 언어 목록에서 읽는다 |
| `load-submission.js` | 지난 제출을 리뷰 폼에 채워 편집 가능한 상태로 만든다. 진입점 넷(코드 리뷰 화면의 버튼과 지난 회차·기록 창·문제 풀이 창)이 이 파일의 `fillReviewForm` 을 쓴다 |
| `finder.js` | 찾기 창(`/`, Ctrl(⌘)+K) — 문제·태그·내 기록·화면을 한 입력칸에서 찾는다. 문제 목록에 없는 번호·slug·URL 은 `/api/problem/lookup` 으로 원래 사이트에서 찾아 연다 |
| `theme.js` | 다크/라이트 테마 토글 (`html[data-theme]`). 첫 페인트 전 확정은 `index.html` `<head>` 인라인 스크립트가 담당 |
| `github.js` | GitHub OAuth 연결 UI |
| `tabs.js` | 왼쪽 메뉴와 화면 전환. `activateTab(name)` 이 유일한 전환 경로다 — 탭별 lazy loader 와 모바일 메뉴 닫기, 주소(`#탭이름`) 기록을 반드시 통과한다. 뒤로·앞으로 가기는 열린 모달을 닫고 주소의 탭을 연다 |
| `home.js` | 홈 탭 — 오늘 풀 문제(추천에서 하나), 사이트별 현황, 이어서 풀기, 최근 리뷰, 복습할 문제, 다시 풀어볼 문제, 제출 달력. 칸마다 따로 조회해 한 칸이 실패해도 나머지는 보인다. 홈 위에 뜬 창이 기록이나 임시 저장본을 바꾸면 `refreshHome()` 을 부른다 |
| `activity-calendar.js` | 제출 달력(하루 한 칸)과 연속 제출일·주별 제출 수. 홈과 통계가 함께 쓴다 |
| `problems.js` | 문제 탭 — DB 의 문제 목록을 조건으로 거르는 표와 '하나 뽑기'. 앱을 열면 `/api/problems/update` 를 한 번 불러 새 문제를 더한다 |
| `modal-accessibility.js` | 모달 접근성 공통 — Esc 닫기·포커스 트랩·초기 포커스·복원을 `registerModal()` 한 곳에서 등록한다. 모달마다 복제하면 새 모달에서 또 빠진다. `escapeCloses: false` 는 Esc 닫기만 끈다(에디터가 든 모달용). `closeOpenModals()` 는 열린 모달을 각자의 닫기 함수로 닫는다(코드 연습장 제외) |
| `viewer-draft.js` | 에디터 임시 저장 — 디바운스 자동 저장·복원·'임시 저장' 버튼. 문제 뷰어만 열 때 `{platform}:{reference}`(언어별 풀이 모드는 `{platform}:{reference}:{language}`) 에 붙는다. 코드 리뷰 탭 에디터는 `review-draft.js` 가 맡는다. `setDraftBlank` 로 등록한 내용(문제 스텁)은 빈 코드로 취급한다. 홈 목록에 보일 문제 제목과 난이도도 함께 보낸다. 앱을 떠날 때(`pagehide`)는 대기 중인 변경을 바로 보낸다 |
| `review.js` | 코드 리뷰 제출 및 결과 표시. 입력한 번호의 문제 이름을 보이고, 뷰어에서 넘어온 풀이 시간을 리뷰와 함께 보낸다 |
| `review-detail.js` | 리뷰 한 회차의 내용(판정·복잡도·더 나은 방법·고칠 점·잘한 점·설명)을 그리고, 다른 문제에서 받은 비슷한 지적을 따로 불러 채운다. 코드 리뷰 화면과 기록 창이 함께 쓴다 |
| `review-rounds.js` | 코드 리뷰 화면의 오른쪽 — 고른 문제의 지난 리뷰를 회차 탭으로 보이고 새 리뷰를 맨 앞에 더한다 |
| `review-draft.js` | 코드 리뷰 탭의 쓰다 만 코드(저장 자리 `review` 하나) — 저장본이 있으면 알리기만 하고 '불러오기'를 눌러야 채운다. 불러오거나 지우기 전에는 새 코드로 덮지 않는다. 리뷰를 마치면 지운다 |
| `review-samples.js` | 코드 리뷰 탭의 예제 실행 — `/api/problem/samples` 로 예제를 받아 백준·CF 는 `/api/execute`, LeetCode 는 `/api/leetcode/run` 으로 돌린다. 판정과 그리기는 뷰어의 함수(viewer-samples.js·leetcode-judge.js)를 쓴다 |
| `recommend.js` | 추천 탭 — 태그별로 묶은 추천 카드(누르면 풀이 창), 분야와 난이도 고르기, 저장한 문제 목록 |
| `recommend-feedback.js` | 추천받은 문제에 남기는 반응 — 추천 카드의 '관심 없음'과 리뷰 내용에 붙는 난이도 평가(`askDifficulty`). 추천으로 보인 문제를 localStorage(`recommend:unrated:v1`)에 기억했다가 그 문제의 리뷰에서만 난이도를 묻고, 반응을 남기면 지운다 |
| `saved-problems.js` | 저장한 문제(나중에 풀기) — 추천 카드·문제 표·문제 풀이 창의 저장 버튼과 담긴 상태 |
| `pane-splitter.js` | 분할 손잡이 — `role="separator"` 요소를 포인터 캡처·화살표 키(PageUp/Down·Home/End, 더블클릭은 기본값)로 움직여 첫 패널 비율을 컨테이너 CSS 변수(%)에 쓰고 localStorage(`viewer:split:v1:*`·`review:split:v1:left`)에 저장한다. 최소 크기는 CSS 가 지키고(clamp() 의 양 끝 — 상하 분할의 아래 패널은 낮은 창에서 min-height 가 지킨다) 여기서는 같은 수치로 aria-valuenow·저장값을 맞춘다. 요소 ID 를 모른다(배선은 problem-modal.js·review.js) |
| `problem-modal.js` | 문제 풀이 창(백준·CF·LeetCode, 메뉴를 뺀 화면 전체·닫기는 ✕ 버튼) — 조회, 리뷰 이동. 본문이 HTML 한 덩어리인 응답(LeetCode)과 섹션별 HTML 응답(백준 `statement_sections_html`, 링크는 새 탭)은 `sanitizeHtml` 로 그린다. `fillCodeSnippet` 이 선택 언어의 공식 스텁을 채운다(에디터가 비었거나 직전 스텁 그대로일 때만). 분할 손잡이 2개(`#pm-split-v`·`#pm-split-h`)를 `attachPaneSplitter` 로 붙이고(최소 px 는 workspace.css 의 clamp() 와 같다) 패널 크기가 바뀌면 `refreshViewerEditor` 가 CodeMirror 를 refresh 한다 |
| `viewer-samples.js` | 문제 풀이 창의 예제 실행(`samples` 가 있는 응답에서만; `judge: 'leetcode'` 면 `leetcode-judge.js` 로 넘긴다)과 직접 입력한 케이스. 결과는 `getSampleVerdict` 가 판정(통과·출력 불일치·런타임 오류·컴파일 오류·시간 초과·실행 불가)하고 `renderSampleResult` 가 그린다 — stderr 는 stdout 과 별개의 블록에 항상 보인다(통과 케이스는 접힘) |
| `problem-panels.js` | 문제 풀이 창의 왼쪽 탭(문제·힌트·질문·메모·지난 제출) |
| `problem-ask.js` | 문제 뷰어 질문 탭. 뷰어가 받은 섹션·예제를 텍스트로 묶고 질문·(선택) 에디터 코드·앞선 문답과 함께 `/api/problem/ask` 로 보낸다. 답은 `renderMarkdown` + KaTeX. 문제를 새로 열면(`resetProblemAsk`) 대화를 비우고, 늦게 온 답은 `askProblem` 세대 확인으로 버린다 |
| `problem-hint.js` | 문제 뷰어의 단계별 힌트 — 누를 때마다 다음 단계 하나를 받는다. 전에 받은 힌트는 문제를 열 때 함께 보인다 |
| `solve-timer.js` | 문제 뷰어의 풀이 시간 — 문제를 열면 재고, 닫았다 다시 열면 이어서 잰다(localStorage `viewer:solve-times:v1`, 최근 100문제). 언어별 풀이 모드에서는 재지 않는다 |
| `leetcode-judge.js` | LeetCode 채점기 경로 — 예제 실행(`/api/leetcode/run`, 케이스 전부 한 요청)·제출(`/api/leetcode/submit`, `#pm-submit-btn`) 결과 렌더. problem-modal.js 의 `currentProblem`·`setReviewOutcome`, viewer-samples.js 의 `currentRunToken`·`resetRunButton` 을 쓴다 |
| `scratchpad.js` | 코드 연습장 — 풀이와 별개로 코드 조각을 stdin 과 함께 `/api/execute` 로 실행하는 창. 왼쪽 메뉴(`#scratch-open-btn`)와 문제 풀이 창의 머리줄(`#pm-scratch-btn`)에서 연다. `aria-modal` 없는 창이라 뒤 화면을 마우스로 그대로 쓰고, 머리 줄 포인터 캡처로 옮기며 창 전체를 뷰포트 안에 둔다. 판정은 viewer-samples.js 의 `getSampleVerdict` 를 출력 비교 없이 쓴다(exit 0 = 정상 종료). 닫으면 숨기기만 해 코드·입력·결과가 새로고침 전까지 남는다. 포커스는 `registerModal`(`escapeCloses: false`) |
| `statistics.js` | 통계 탭 — 자주 막히는 태그, 반복되는 약점, 나머지 칸의 조회. 태그와 약점의 문제를 누르면 그 기록으로 간다 |
| `solved-charts.js` | 난이도별 푼 문제(도넛과 숫자표)와 달마다·주마다 푼 문제 수 |
| `tier-chart.js` | 난이도 변화 그래프(백준 티어·CF 레이팅·LeetCode 난이도) |
| `chart-canvas.js` | Chart.js 그래프가 함께 쓰는 것 — 색과 글꼴을 CSS 변수에서 읽고, 그리기·지우기, `data-theme` 이 바뀌면 다시 칠하기 |
| `history.js` | 기록 탭 — 문제마다 한 줄인 표와 펼치면 나오는 회차. 다른 탭에 다녀와도 고른 조건이 남는다. `openHistoryTab(조건)` 은 조건을 걸고 탭을 연다 |
| `review-modal.js` | 리뷰 기록 창 — 문제 하나의 모든 회차, 메모와 즐겨찾기, 언어별 풀이, 제출 코드 비교, 대기 기록의 AI 리뷰와 README 다시 올리기 |
| `problem-marks.js` | 즐겨찾기와 메모 — 리뷰 기록 창과 문제 풀이 창의 메모 탭이 함께 쓴다. 창을 닫을 때 저장하지 않은 메모를 보낸다 |
| `code-diff.js` | 두 코드의 줄 단위 차이(최장 공통 부분 수열) — 리뷰 기록 창의 이전 회차와 비교. 줄 수의 곱이 400만을 넘으면 비교하지 않는다 |
| `language-solutions.js` | 언어별 풀이 — 리뷰 기록 모달의 '언어별 풀이' 칸(언어마다 최신 하나: 코드 보기·이어서 풀기·저장소에 올리기, 원래 풀이 언어를 뺀 언어로 새로 풀기)과 문제 뷰어의 언어별 풀이 모드(`openProblemModal(..., {solutionLanguage})`). 모드는 언어 선택을 고정하고 임시 저장 자리를 언어마다 나누며, 임시 저장본이 없으면 저장된 풀이를 채운다. '풀이 저장' 은 예제 결과와 상관없이 저장하고, 칩으로 다른 저장 언어로 다시 연다. 닫으면 언어 고정을 풀고 모드 전 언어로 되돌린다 |
| `report.js` | 종합 분석 리포트 — 만들기, 저장된 리포트 고르기와 나란히 비교, 삭제, 약한 분야로 추천받기 |
| `import-history.js` | 가져온 기록 목록 표시, 필터/페이징, 코드 보기, AI 리뷰 요청(한 번에 5개까지 골라 차례로) |
| `import-sources.js` | 자동 가져오기 — 페이지를 다 읽은 뒤 `/api/import-sources/run` 을 한 번 부르고, 등록한 계정과 마지막 결과를 보인다 |
| `import-github.js` | BaekjoonHub GitHub import 버튼 핸들러 |
| `import-codeforces.js` | Codeforces import 버튼 핸들러 |
| `import-leetcode.js` | LeetCode import 버튼 핸들러 |

---

## 주요 호출 관계

| Caller | Callee | 목적 |
|--------|--------|------|
| `server.py` | `db.run_migrations` | lifespan 기동 시 Alembic `upgrade head` |
| `routes/problems.py` | `services.problem_query.parse_problem_query` · `definitions.problem_tags.resolve_tag_keys` · `db.search_problems` · `db.pick_random_problem` | 검색어·태그를 조건으로 바꿔 문제 목록에서 찾기 |
| `routes/problems.py` | `services.problem_catalog.update_due_catalogs` | 확인한 지 일주일이 지난 사이트의 새 문제 더하기 |
| `services/problem_catalog.py` | `clients.list_boj_problems_after` · `list_codeforces_problems` · `list_leetcode_problems` | 사이트별 문제 목록 읽기 |
| `services/problem_catalog.py` | `db.claim_problem_catalog` · `db.save_problems` · `db.schedule_problem_catalog` | 이번 확인을 선점하고, 문제를 저장하고, 다음 확인 시각을 남기기 |
| `routes/problem_resolve.py` | `clients.get_codeforces_problem_information` | CF 문제 메타데이터 조회 |
| `routes/problem_resolve.py` | `clients.get_leetcode_problem_information` | LeetCode 문제 메타데이터 조회 (번호·slug·URL → slug) |
| `routes/problem_resolve.py` | `clients.get_problem_information` | BOJ 문제 메타데이터 조회 |
| `routes/review.py` · `routes/solved.py` | `llm.code_review.analyze_code` | LLM 코드 분석 (모델은 `OPENAI_MODEL`, 기본 gpt-4o — `.env.example` 은 Gemini 호환 엔드포인트도 안내한다) |
| `routes/review.py` | `db.save_review` | 리뷰 결과 저장 |
| `routes/pending_review.py` | `db.save_review` | 리뷰 대기 행 저장 (push 성공 후에만) |
| `routes/rereview.py` | `llm.code_review.analyze_code` | 대기 행 재리뷰 |
| `routes/rereview.py` | `db.update_pending_review` | 대기 행을 리뷰 결과로 갱신 + 태그 통계 첫 집계 |
| `routes/repository_upload.py` | `clients.push_files_to_github` | 코드+README 단일 커밋 GitHub push |
| `routes/language_solutions.py` | `clients.push_files_to_github` | 언어별 풀이 코드 파일 하나 커밋(README 없음) |
| `routes/problem_codeforces.py` | `clients.scrape_codeforces_problem` | CF 문제 본문 스크래핑 |
| `routes/problem_codeforces.py` | `routes.statement_translation.translate_or_keep_original` | CF 본문 한국어 번역 |
| `routes/problem_codeforces.py` | `routes.problem_cache.run_deduplicated` · `save_result` | 응답 캐시 조회·동시 요청 병합·저장 |
| `routes/problem_cache.py` | `db.get_cache` · `db.set_cache` | 번역까지 끝난 뷰어 응답의 DB 저장본 |
| `routes/statement_translation.py` | `llm.statement_translator.translate_statement` | 본문 번역, 실패 시 원문 |
| `routes/problem_leetcode.py` | `clients.scrape_leetcode_problem` · `clients.leetcode_judge.split_example_cases` · `routes.statement_translation.translate_or_keep_original(html=True)` · `routes.problem_cache` | LeetCode 본문 조회·예제 케이스 분할·HTML 보존 번역·캐시 |
| `routes/problem_boj.py` | `clients.scrape_boj_problem` · `llm.statement_translator.is_foreign_statement` · `routes.statement_translation.translate_or_keep_original(html=True)` · `routes.problem_cache` | 백준 본문·제한·예제 수집·외국어 본문 번역·캐시 |
| `routes/leetcode_judge.py` | `clients.scrape_leetcode_problem`(question_id) · `clients.leetcode_judge.run_examples / submit_solution` | LeetCode 채점기 예제 실행·제출 |
| `routes/import_leetcode.py` | `clients.get_leetcode_user_submissions` | LeetCode AC 제출 조회(세션 쿠키 유무에 따라 코드 포함 여부) |
| `routes/repository_upload.py` | `services.solution_readme.build_readme` | 올릴 README 본문 만들기 |
| `services/solution_readme.py` | `clients.convert_tex_markers_to_markdown` | README 의 수식 이미지 마커 → 마크다운 |
| `routes/execute.py` | 실행 전용 서비스 POST /run | ID 토큰을 붙여 코드 실행을 위임(EXECUTOR_URL) |
| `routes/statistics.py`·`routes/recommend.py`·`routes/report.py` | `routes.average_difficulty.get_average_difficulty` | 평균 난이도 조회 + 화면 이름(내부에서 `db.get_average_tier`/`get_average_codeforces_rating`) |
| `routes/report.py` | `llm.cumulative_report.get_cumulative_analysis` · `services.recommender.find_weak_core_tags` · `definitions.weakness_types.group_weaknesses` | LLM 종합 리포트 생성(반복되는 약점을 함께 넣는다), 추천으로 이을 약한 분야 |
| `routes/similar_weaknesses.py` | `llm.similar_weaknesses.find_similar_weaknesses` | 비슷한 지난 지적(내부에서 `llm_client` 의 임베딩 호출과 `db.find_similar_weaknesses`) |
| `routes/problem_hint.py` | `llm.problem_tutor.write_hint` | 단계별 힌트 생성(받은 적 없는 단계만) |
| `routes/problem_marks.py` | `services.repeat_schedule.list_due_repeats` | 오늘까지 복습할 문제 |
| `routes/import_sources.py` | `import_from_github` · `import_codeforces_history` · `import_leetcode_history` | 자동 가져오기 — 직접 가져오기 라우트의 함수를 그대로 부른다 |
| `llm/code_review.py` · `llm/cumulative_report.py` · `llm/statement_translator.py` · `llm/problem_tutor.py` | `llm.claude_gate.ask_claude` | Claude 구독 답을 먼저 받는다(None 이면 `llm_client`) |
| `llm/claude_gate.py` | `llm.claude_client.complete` | Claude Agent SDK → CLI 원샷 호출 |
| `routes/problem_ask.py` | `llm.problem_tutor.answer_question` | 문제 질문 답변(내부에서 `claude_gate.ask_claude` → 없으면 `llm_client`) |
| `routes/import_github.py` | `clients.get_baekjoonhub_problems` | BaekjoonHub 저장소 트리 파싱 |
| `routes/import_github.py` | `clients.get_problems_bulk` | 대량 문제 정보 조회 |
| `routes/import_codeforces.py` | `clients.get_codeforces_user_submissions` | CF 제출 기록 조회 |
| `services/recommender.py` | `db.get_unsolved_problems` | 추천 태그·난이도의 안 푼 문제를 많이 푼 순으로 |
| `routes/problems.py` · `routes/recommend.py` | `definitions.difficulty_levels.check_level_range` | 난이도 범위 검증(끝값·최소 ≤ 최대) |
| `services/recommender.py` | `db.get_tag_weakness_data` | 태그 취약점 점수 데이터 조회(`min_tier` 이상 문제 수 `near_count` 포함, `tag_key` 로 옛 이름·새 이름을 핵심 태그 하나로 묶어 센다) |
| `routes/github_connection.py` | `clients.exchange_github_code` | GitHub OAuth 토큰 교환 |
| `routes/google_login.py` | Authlib `google.authorize_redirect` · `google.authorize_access_token` · `login_gate.make_session` | 구글 로그인 → 세션 쿠키 |
| `routes/github_connection.py` | `db.save_github_settings` | GitHub 토큰 저장 |
| `problem-modal.js` | `GET /api/problem/boj/{번호}` · `GET /api/problem/codeforces/{reference}` · `GET /api/problem/leetcode/{slug}` | 문제 내용 조회 (플랫폼 표의 `getViewerUrl`) |
| `viewer-samples.js` | `POST /api/execute` | 샘플 테스트 코드 실행(백준·CF) |
| `scratchpad.js` | `POST /api/execute` | 코드 연습장 실행 |
| `problems.js` | `GET /api/problems` · `GET /api/problems/random` · `POST /api/problems/update` | 문제 표 / 하나 뽑기 / 새 문제 더하기 |
| `finder.js` | `GET /api/problems` · `GET /api/reviews/grouped` | 찾기 창의 문제 / 내 기록 |
| `finder.js` · `review.js` | `GET /api/problem/lookup` | 번호·slug·URL → 정규 식별자·제목·난이도 |
| `home.js` | `GET /api/recommend` · `GET /api/overview` · `GET /api/repeats` · `GET /api/drafts` · `GET /api/reviews/grouped` | 오늘 풀 문제 / 홈 현황 / 복습할 문제 / 이어서 풀기 / 다시 풀어볼 문제·최근 리뷰 |
| `home.js` | `POST /api/repeats/{platform}/{reference}` | 복습했다고 남기기 |
| `home.js` | `POST /api/drafts/{key}` | 이어서 풀기의 '지우기'(빈 코드 저장) |
| `routes/problem_lookup.py` | `routes.problem_resolve.resolve_problem_information` | CF·LeetCode 문제 메타 조회(스냅샷) |
| `routes/problem_lookup.py` | `clients.get_problem_information` | 백준 문제 메타 조회(solved.ac) |
| `leetcode-judge.js` | `POST /api/leetcode/run` · `POST /api/leetcode/submit` | LeetCode 채점기 예제 실행·제출 |
| `review.js` | `POST /api/review` | AI 코드 리뷰 요청 |
| `review.js` | `POST /api/review/pending` | 리뷰 실패 시 리뷰 없이 GitHub 등록 |
| `history.js` | `GET /api/reviews/grouped` | 기록 표 |
| `history.js` · `review-modal.js` · `review-rounds.js` · `problem-panels.js` | `GET /api/reviews/problem/{platform}/{reference}` | 문제 하나의 모든 회차 |
| `review-detail.js` | `GET /api/reviews/{id}/similar-weaknesses` | 다른 문제에서 받은 비슷한 지적 |
| `review-modal.js` | `POST /api/rereview/{platform}/{reference}` | 대기 기록의 AI 리뷰 실행 + README 갱신 |
| `recommend.js` | `GET /api/recommend` | 문제 추천 요청 |
| `recommend-feedback.js` | `POST /api/recommend/feedback` · `DELETE /api/recommend/feedback/{platform}/{reference}` | 추천받은 문제의 반응 저장 / 되돌리기 |
| `import-history.js` | `GET /api/solved-history` | 가져온 기록 목록 조회 |
| `load-submission.js` | `GET /api/reviews/problem/{platform}/{reference}` | 지난 제출 코드·언어·문제 설명 조회 |
| `viewer-draft.js` | `GET /api/drafts/{key}` · `POST /api/drafts/{key}` | 임시 저장본 복원 / 자동·수동 저장 |
| `language-solutions.js` | `GET`·`POST /api/language-solutions/{platform}/{reference}` · `POST .../{language}/push` | 언어별 풀이 조회·저장·저장소에 올리기 |
| `problem-ask.js` | `POST /api/problem/ask` | 문제 뷰어 질문 |
| `problem-hint.js` | `GET /api/problem/hints/{platform}/{reference}` · `POST /api/problem/hints` | 받은 힌트 조회 / 다음 단계 힌트 |
| `review-draft.js` | `GET`·`POST /api/drafts/review` | 코드 리뷰 탭의 쓰다 만 코드 |
| `review-samples.js` | `GET /api/problem/samples` · `POST /api/execute` · `POST /api/leetcode/run` | 리뷰 전 예제 실행 |
| `saved-problems.js` | `GET`·`POST /api/saved-problems` · `DELETE /api/saved-problems/{platform}/{reference}` | 나중에 풀기에 담기·빼기 |
| `problem-marks.js` | `POST /api/problem-marks/{platform}/{reference}` | 메모·즐겨찾기 저장 |
| `statistics.js` · `tier-chart.js` | `GET /api/stats` · `GET /api/overview` · `GET /api/weaknesses?platform=` · `GET /api/tier-history?platform=` | 태그 통계와 푼 문제 / 제출 달력 / 반복되는 약점 / 난이도 변화 |
| `report.js` | `GET`·`POST /api/reports` · `DELETE /api/reports/{id}` | 저장된 리포트 목록 / 새로 만들기 / 삭제 |
| `import-sources.js` | `GET /api/import-sources` · `POST /api/import-sources/run` · `DELETE /api/import-sources/{platform}` | 자동 가져오기 계정 / 하루 한 번 실행 / 끄기 |

---

## 보안 경계

| # | 위치 | 무엇을 막는가 |
|---|------|----------|
| 1 | `routes/execute.py` · `executor/` | 임의 코드 실행을 **앱 밖으로 분리**했다. 앱은 실행하지 않고 `EXECUTOR_URL` 로 위임한다. 앱 프로세스 안에서 돌리면 `_SAFE_ENVIRONMENT_KEYS` 필터·`cwd` 격리·`-I` 를 다 걸어도 ① 네트워크 egress → GCE 메타데이터 서버 → 런타임 SA 토큰, ② `/proc/1/environ` → 앱 환경변수 전체(`USER` 가 `CMD` 앞이라 uvicorn 도 같은 uid 로 뜬다)가 남고, 둘 다 컨테이너 안에선 막을 수 없다(네트워크 차단은 `NET_ADMIN` 필수). 그래서 신뢰 경계를 밖에 세웠다 — 아래 10번. `EXECUTOR_URL` 이 없으면 `/api/execute` 는 403 이다. 위임 배선은 `tests/test_execute_delegation.py` 가 고정 |
| 2 | `db/` | 쿼리는 SQLAlchemy ORM 으로만 만든다 — 전부 파라미터 바인딩되어 SQL injection 표면이 없다 |
| 3 | `routes/github_connection.py` | OAuth 실패 시 예외 메시지 redirect URL 노출 제거, 서버 로그만 기록 |
| 4 | `server.py` | `CORSMiddleware` 추가 (환경변수 `CORS_ORIGINS`로 허용 출처 설정) |
| 5 | `server.py` | 전역 예외 핸들러 — DB 연결 실패(`OperationalError`)는 503 + 안내, 그 외 미처리 예외는 500 generic(내부 상세 비노출) + traceback 로깅 |
| 6 | `routes/api_schemas.py` | `ExecuteRequest` validator: 코드 50,000자, 입력 10,000자, timeout 1~10초 제한 |
| 7 | `.github/workflows/deploy.yml` | 접근 정책을 **코드가 정본**으로 갖는다 — 앱은 `--allow-unauthenticated`(공개 운영 결정), 실행 서비스만 `--no-allow-unauthenticated`. 명시하지 않으면 배포가 기존 IAM 을 "보존" 하므로, 콘솔에서 바뀐 상태가 배포로 되돌아가지 않는다 |
| 8 | `routes/repository_upload.py` | `merge_github_target` 은 저장소·토큰을 **짝으로만** 받는다. 한쪽만 override 하면 나머지가 저장된 값으로 폴백해, 요청자가 고른 저장소에 저장된 토큰(`scope=repo`)으로 커밋된다 |
| 9 | `routes/api_schemas.py` | `PushReviewRequest` 의 경로·README 로 나가는 필드에 상한 — title/tier_name/language 200자, tags 30개×100자, url 은 `http(s)` 500자. 없으면 요청 1건으로 수 MB README 를 커밋하거나 경로 길이 한계를 넘긴다 |
| 10 | `executor/` · `.github/workflows/deploy.yml` | 실행 전용 Cloud Run 서비스 `algo-executor`. 이미지에 앱 코드·DB·시크릿이 없고(`--clear-env-vars`), 런타임 SA `algo-executor-run` 에는 **IAM 역할이 하나도 없다** — 제출 코드가 메타데이터 서버에서 토큰을 받아도 그 토큰으로 할 수 있는 일이 없다. NAT 없는 서브넷으로 Direct VPC egress(`--vpc-egress all-traffic`)를 걸어 외부 통신을 끊고, `--no-allow-unauthenticated` + 앱 SA 에만 `run.invoker` 로 호출자를 앱으로 제한한다 |
| 11 | `executor/runner.py`, `executor/main.py` | 실행 자원 상한 — 스트림당 출력 64KB(넘는 바이트는 읽어서 버린다: 파이프를 비워야 자식이 막히지 않는다), stdin 64KB, 실행 10초, 그리고 **프로세스 그룹째 종료**(`start_new_session` + `killpg`). 직접 자식만 죽이면 제출 코드가 남긴 손자가 인스턴스 수명 동안 CPU 를 계속 쓴다. 새 세션으로 그룹을 벗어난 프로세스는 다음 요청의 소스와 결과를 바꿀 수 있어, 실행이 끝날 때마다 컨테이너의 다른 프로세스를 모두 죽이고 회수한다(`_kill_leftovers`). 실행기가 PID 1 일 때만 동작하므로 이미지의 `CMD` 는 `exec` 로 띄워야 하고, 요청은 `executor/main.py` 의 락이 한 번에 하나만 실행한다. 배포 스모크가 실행기의 PID 를 확인한다. 제출 코드가 실행기에 직접 요청해 자신의 실행이 끝난 뒤 돌 실행을 예약하지 못하게, 컨테이너 자신의 주소에서 온 요청은 403 으로 거절한다(uvicorn 의 `--no-proxy-headers` 가 있어야 주소를 속이지 못한다). 제출 코드가 실행기의 자원 상한을 바꾸면 다음 실행이 물려받으므로, 실행 뒤 상한이 시작 때와 다르면 인스턴스를 끝내고 그 전에 온 요청은 실행하지 않는다. Cloud Run 의 `--concurrency 1` 도 이 경계의 일부다. 실행 중에 겹쳐 들어온 요청에는 제출 코드가 실행기 대신 응답할 수 있다. `tests/test_executor_runner.py` 가 출력 상한·시간 초과·프로세스 그룹 종료·남은 프로세스 종료·상한이 바뀐 인스턴스 종료를, `tests/test_executor_main.py` 가 컨테이너 자신의 주소에서 온 요청 거절을 고정. 인스턴스는 요청 사이에 재사용되므로 컴파일러가 제출 코드가 쓸 수 있는 곳(`/tmp`·`$HOME`)에서 설정을 찾지 않게 한다 — Go 는 `go` 명령(상위 디렉터리의 `go.mod`·`go.work`, `$HOME` 의 환경 파일을 읽는다) 대신 컴파일러·링커를 직접 부르고 표준 라이브러리는 root 소유로 미리 컴파일해 둔다. Rust 는 rustup 래퍼(`rust-toolchain.toml` 을 따른다)가 아닌 rustc 바이너리를 쓴다 |
| 12 | `routes/execute.py` · `routes/rate_limit.py` | `/api/execute` 는 인증이 없는 공개 엔드포인트다 — `X-Forwarded-For` 첫 항목 당 분당 30회로 제한한다(`request.client` 는 GFE 다). Cloud Run 은 클라이언트가 보낸 `X-Forwarded-For` 를 버리지 않으므로 이 키는 요청자가 정할 수 있다 — 그래서 헤더가 무엇이든 성립하는 전역 분당 120회 상한을 함께 건다. 실행 서비스의 `--max-instances 5` 가 비용 상한이고, 이 전역 상한이 그 비용 상한을 지킨다 |
| 13 | `routes/leetcode_judge.py` | `/api/leetcode/run`·`/api/leetcode/submit` 은 서버에 설정된 **소유자의 LeetCode 세션**으로 코드를 실행·제출한다(제출은 계정 기록에 남는다). 요청자는 15번 로그인이 한정하고, 여기에는 요청자 구분 없는 프로세스 전역 분당 20회(run·submit 합산) 상한이 있다 — 몰린 호출로 계정이 제한되는 것을 막는 몫이고, 소진되면 소유자도 1분간 429 다 |
| 14 | `llm/claude_client.py` | Claude 구독 호출에는 **도구를 하나도 주지 않는다**(빈 `--tools`, 설정 파일·MCP 미사용, 1턴). 프롬프트에 외부 문제 본문과 사용자 코드가 실려서, 도구가 있으면 그 안의 지시문이 컨테이너에서 명령을 실행하거나 `/proc/1/environ` 같은 파일을 읽게 할 수 있다. 도구가 없어도 CLI 는 기본값으로 프롬프트 속 `@<경로>` 를 추론 전에 파일 내용으로 펼친다 — `verbatim_prompts=True` 로 끈다(CLI 2.1.248 이상이어야 먹는다. CLI 는 SDK 휠에 들어 있어 SDK 와 함께 올라가고, 이 옵션이 없는 옛 SDK 에서는 `tests/test_claude_client.py` 가 실패한다). SDK 는 배포마다 최신 CLI 를 받으려고 버전을 고정하지 않는다 — 휠만 받고(`--only-binary`, sdist 에는 CLI 가 없다), 고정된 다른 의존성 때문에 최신이 깔리지 않으면 Dockerfile 이 빌드를 멈춘다. 빈 `--tools`, 설정 파일·MCP 미사용, `verbatim_prompts` 는 `tests/test_claude_client.py` 가 고정. 요청자는 가리지 않는다 — 요청자 제한은 15번 로그인이 맡는다 |
| 15 | `login_gate.py` · `routes/google_login.py` | 운영 앱은 허용한 구글 계정(`LOGIN_ALLOWED_EMAILS`)으로 로그인한 요청만 받는다. 세션은 서버에 저장하지 않는 서명 쿠키(HttpOnly·SameSite=Lax·30일, 서명 키는 `GOOGLE_CLIENT_SECRET` 에서 파생)이고, 검증할 때마다 허용 목록을 다시 본다. 로그인 없이 통과하는 경로는 `/health`·`/api/execute`(배포 워크플로의 무인증 점검)·로그인 흐름·`/static/` 뿐이다. Cloud Run(`K_SERVICE`) 위에서 로그인 설정이 빠지거나 `APPLICATION_URL` 이 https 주소가 아니면(설정하지 않으면 기본값 `http://localhost:8080` 이라 콜백이 localhost 로 간다) 열리는 대신 503 으로 막힌다. 콜백은 state 쿠키 대조 → ID 토큰의 서명·발급자·대상·만료·nonce(Authlib) → `email_verified` → 허용 목록 순으로 확인한다. `tests/test_login_gate.py`·`tests/test_google_login_route.py` 가 state 불일치, ID 토큰의 대상, 이메일 인증, 허용 목록, 세션 서명과 만료, 공개 경로, 설정 누락 503 을 고정 |

### 접근 통제 — 운영은 구글 로그인

이 앱은 사용자 구분 없이 **소유자 한 명의 자원**을 쓴다 — DB 에 저장한 GitHub OAuth 토큰
(`scope=repo`), 서버에 설정한 LeetCode 세션과 Claude 구독 토큰. 그래서 **서비스에 들어올 수 있는
사람 = 이 자원을 쓸 수 있는 사람**이다.

Cloud Run 은 공개(`--allow-unauthenticated`, 위 7번)라 URL 만 알면 요청이 닿는다. 그래서 운영 앱은 `login_gate` 가 **허용한 구글 계정으로 로그인한
요청만** 라우터에 들인다(위 15번). 로그인 없이 닿는 곳은 `/health`, `/api/execute`(레이트리밋 +
격리 실행 서비스, 12번), 로그인 흐름, 정적 자산뿐이다. 로그인하지 않은 요청이 아래에 닿으면 401 이다:

- `GET /auth/github/repos` — 비공개 저장소 이름 전량 조회
- `POST /api/push-review` · `/api/import-codeforces` · `/api/import-leetcode` — 저장된 토큰으로 연결된 저장소에 커밋
- `DELETE /auth/github` · `POST /auth/github/repo` — 연결 해제 / 대상 저장소 변경
- `GET /api/reviews/problem/...` — 저장된 소스코드·리뷰 전문 열람
- `POST /api/import-sources/run` — 등록한 계정의 새 기록을 가져와 연결된 저장소에 커밋
- `POST /api/reports` · `POST /api/problem/hints` · `/api/problem/codeforces/...` — 무제한 유료 LLM 호출
- `GET`·`DELETE /api/reports` · `/api/problem-marks/...` · `/api/saved-problems` — 리포트·메모·담은 문제 열람과 변경
- `DELETE /api/solved-history` — 가져온 기록 전량 삭제
- `GET /api/drafts` · `GET`·`POST /api/drafts/{key}` — 작성 중인 문제 목록, 코드 열람·덮어쓰기(빈 코드로 삭제)
- `GET`·`POST /api/language-solutions/...` — 언어별 풀이 코드 열람·덮어쓰기, 저장된 토큰으로 연결된 저장소에 커밋
- `POST /api/leetcode/run` · `/api/leetcode/submit` — 소유자의 LeetCode 세션으로 코드 실행·제출(제출 기록 오염, 인스턴스당 분당 20회)
- `POST /api/problem/ask` · 리뷰 · 리포트 · 번역 — `CLAUDE_CODE_OAUTH_TOKEN` 이 설정돼 있으면 소유자의 Claude 구독 사용량을 쓴다(동시 2개). 질문과 번역은 DB 없이도 돈다 — 온디맨드 Cloud SQL 이 정지해 있어도 막히지 않는다


---

## 조용한 오답이 나는 지점

테스트가 없으면 잡히지 않고, 실패하지도 않으면서 결과만 틀리는 곳이다.

| 지점 | 내용 | 방어 |
|------|------|------|
| `routes/problem_resolve.py` `resolve_statement` | 요청에 `problem_statement` 가 있으면 무조건 그것을 쓴다. 폼에 앞 문제의 본문이 남아 있으면 다른 문제를 그 본문으로 리뷰한다 | `load-submission.js` 와 `review-draft.js` 가 본문이 없어도 `''` 를 대입한다 |
| LeetCode 행의 `problem_id`·`tier` | `problem_id` 는 BOJ 번호와, `tier` 1~3 은 BOJ Bronze 와 겹친다. 플랫폼 필터 없이 조회하면 BOJ 통계와 추천 제외 목록에 섞이고, `tier_name` 이 비면 BOJ 티어 이름으로 채워진다 | BOJ 전용 조회는 `platform == "boj"` 를 건다. LeetCode 는 `get_leetcode_difficulty_label` 로 `tier_name` 을 채운다 |
| `reviews.language` | 자유 문자열이다. 가져오기는 채점 사이트의 원문(`"GNU G++17 7.3.0"`)을 저장해, 선택칸에 그대로 넣으면 빈 선택이 된다 | `chooseSubmissionLanguage` 가 option 이 있는지 확인하고, 없으면 `detectLanguage` 로 추론한다 |
| 언어 문자열 ↔ 파일 확장자 | `get_file_extension` 이 만든 확장자를 `convert_extension_to_language` 가 모르면 다시 가져올 때 `language` 가 비고, 재리뷰가 저장소에 다시 올리지 못한다. 빈 `language` 로 올려도 같은 상태가 된다 | 요청자가 언어를 고르는 라우트는 `require_language` 를 부른다. `/api/review-imported` 는 요청자가 언어를 고칠 수 없어 부르지 않는다. `tests/test_file_extensions.py` 가 고정 |
| 탭 전환 | 전환 로직을 복제하면 탭별 lazy loader, 모바일 메뉴 닫기, 주소 기록을 건너뛴다 | `activateTab` 한 곳에만 둔다 |
| 본문 수집 실패 문자열 | `get_problem_statement` 같은 수집 함수는 실패를 예외가 아니라 문자열로 돌려준다. 거르지 않으면 LLM 프롬프트의 문제 설명 자리에 오류 문구가 들어간다 | LLM 에 넘기는 본문은 `resolve_statement` 를 거친다(`is_scrape_failure`). 실패 문구를 바꾸면 판별 접두사도 바꾼다. `tests/test_scrape_failure_contract.py` 가 백준·Codeforces 생산자를 실제로 불러 고정 |
| BOJ 저장소 경로 | 폴더명은 BaekjoonHub 규칙이라 공백이 `U+2005`, 특수문자가 전각이다. 티어 폴더도 저장 당시 값이라, DB 값으로 경로를 조립하면 404 가 난다 | `get_baekjoonhub_problems` 가 트리를 한 번 받아 번호로 찾는다 |
| README 다시 올리기 | 수집 실패를 빈 본문으로 보고 올리거나, 문제 설명이 없는 가져오기 README 를 올리면 저장소의 문제 설명과 리뷰가 지워진다 | `push_review_bundle` 은 본문 수집에 실패했는데 README 가 있으면 502 다. `push_solution` 은 README 가 있으면 올리지 않는다. `tests/test_push_review_bundle_sections.py`·`tests/test_import_leetcode_route.py` 가 고정 |
| 난이도 변화 그래프 | 문제마다 마지막 회차를 쓰면, 오래된 문제를 다시 제출할 때 그 점이 시계열에서 뒤로 옮겨 가 지난 구간의 값이 바뀐다 | `get_tier_history` 가 문제당 첫 회차만 준다. `tests/test_db_tier_history.py` 가 고정 |
| 뷰어에 남은 본문과 붙여넣은 본문 | 뷰어를 닫아도 `currentProblem` 은 남는다. 화면이 `resolve_statement` 와 다른 우선순위로 고르면 LLM 리뷰와 GitHub README 의 문제 설명이 갈린다 | `review.js` 의 `buildPushReviewBody` 도 붙여넣은 본문을 먼저 쓴다 |
| 가져온 기록 목록 | `/api/review-imported` 는 서버의 `solved_history` 행을 지운다. 화면의 DOM 만 고치면 지운 항목이 되살아난다 | `requestImportedReview` 가 성공이든 실패든 목록을 다시 받는다 |
| 서드파티 CDN | `marked`·`DOMPurify`·KaTeX·Chart.js 를 확인 없이 부르면, CDN 이 막힐 때 저장까지 끝난 리뷰가 화면에서 사라진다 | 부르기 전에 있는지 확인한다. 마크다운은 `renderMarkdown` 한 곳이 평문으로 폴백한다 |
| 503 과 빈 데이터 | `res.ok` 를 안 보면 DB 정지(503)가 빈 목록으로 보여 "기록이 없습니다"가 된다 | 요청은 `api-requests.js` 의 `fetchJsonOk` 를 거친다 |
| CodeMirror 모드 로드 순서 | `mode/rust` 는 `addon/mode/simple` 이 먼저 로드돼야 한다. 순서가 바뀌면 Rust 하이라이팅만 빠진다 | `index.html` 에서 addon 을 모드 스크립트보다 앞에 둔다 |
| 모달 위치와 Esc | 화면 섹션 안에 둔 모달은 다른 탭에서 열 수 없다. CodeMirror 는 Esc 를 위로 흘려보내, 에디터가 든 창까지 Esc 로 닫힌다 | 창은 body 직하위에 두고 `registerModal` 로 등록한다. 에디터가 든 창은 `escapeCloses: false` 로 둔다 |
| 문제 뷰어의 임시 저장 | 에디터를 비우기 전에 `bindDraft` 하거나, 저장본을 못 읽었는데 자동 저장을 켜면 저장본이 빈 값이나 새 타이핑으로 덮인다 | 비운 뒤에 `bindDraft` 한다. 읽는 동안 에디터를 잠그고, 읽기에 성공한 자리만 자동 저장한다. 닫거나 다른 문제를 열면 `unbindDraft` 가 대기분을 저장한다. `tests/js/viewer-draft.test.mjs` 가 고정 |
| 늦은 응답 | 문제·플랫폼·탭을 바꾼 뒤에 온 응답이 새 화면을 덮는다. 문제 뷰어에서는 예제 실행과 push 에 앞 문제의 데이터가 섞인다 | 시작할 때 세대 토큰(뷰어는 `currentProblem` 객체)을 잡고 `await` 뒤에 비교한다. `finally` 의 복원도 같은 확인 뒤에 한다 |
| JS 전역 스코프 | 모든 파일이 전역 렉시컬 환경 하나를 쓴다. 최상위 이름이 겹치면 나중 파일이 SyntaxError 로 실행되지 않는데, 파일별 `node --check` 와 pytest 는 못 잡는다. `index.html` 에 안 실린 파일은 죽은 코드가 된다 | CI 가 `scripts/check_js.py` 를 돌린다 — 파일별 구문, 합본 파싱, 선언 충돌, `?v=` 참조 |
| 테스트 DB 격리 | 테스트는 대상 DB 에 마이그레이션을 돌리고 전 테이블을 `DELETE` 한다. `.env` 의 `DATABASE_URL` 은 `DB_TYPE` 보다 우선하므로, 방언을 `DB_TYPE` 으로 판정하면 실 DB 에 붙는다 | `tests/conftest.py` 가 해석된 URL 로 방언을 정하고, `assert_disposable_target` 이 버려도 되는 DB 가 아니면 멈춘다. `tests/test_conftest_isolation_guard.py` 가 고정 |
| 예외 원문의 응답 노출 | Codeforces 서명 요청은 키를 쿼리스트링에 넣어 requests 예외 메시지에 키가 실린다. openai SDK 의 오류 메시지에는 제공자 응답 본문이 실린다 | `_request_codeforces_api` 가 예외를 원문 없는 것으로 바꾸고, 라우터는 `build_upstream_failure` 처럼 타입명만 보낸다. `tests/test_codeforces_credentials.py`·`tests/test_upstream_failure_mapping.py` 가 고정 |
| `json.dumps(None)` | 리스트 필드의 `None` 은 `"null"` 로 저장돼 예외 없이 통과하고 API 가 `null` 을 내보낸다 | `normalize_review_result` 가 정규화하고, `save_review`·`update_pending_review` 도 `or []` 로 막는다. `tests/test_review_result_normalization.py` 가 정규화를 고정 |
| 실패와 빈 결과 | 백준 문제 목록은 빈 쪽을 끝으로 본다. 실패를 빈 목록으로 돌려주면 수집이 덜 된 채 다음 주기까지 쉰다. 문제 목록이 빈 것은 사용자의 기록 부족으로 안내되기 쉽다 | 목록 읽기는 실패를 예외로 올린다. 추천은 문제 목록이 비어 있으면 `error` 에 이유를 싣는다 |
| `tag_statistics` 파생 캐시 | 증분 갱신은 리뷰 저장 경로만 지난다. 백필로 들어온 행은 빠지고, 전면 재계산은 `get_tag_statistics` 를 부를 때만 돈다 | 그 함수가 60초마다 전면 재계산한다(동시 실행은 잠금으로 막는다). 추천은 이 표를 읽지 않고 `reviews` 에서 센다. `tests/test_tag_statistics_incremental.py` 가 증분을 고정 |
| 플랫폼별 모집단 | 한 플랫폼의 집계를 다른 플랫폼에 쓰면 태그 이름이 겹칠 때만 판정이 섞여 눈에 안 띈다. 기록 유무로 플랫폼을 추론하면 두 플랫폼을 쓰는 사용자가 한쪽을 못 본다 | BOJ 전용 `get_tag_statistics` 밖의 태그 집계(`get_platform_tag_statistics`·`get_tag_weakness_data`)는 플랫폼을 인자로 받고, 통계·리포트 API 는 `platform` 쿼리 파라미터를 받는다 |
| 폴더명·URL 이 되는 문제 제목 | `?`·`#` 를 인코딩하지 않으면 경로가 잘려 파일끼리 덮어쓰는데 GitHub 는 2xx 를 준다. `/` 는 폴더가 한 단계 깊어져 다시 가져올 때 빠진다 | `_encode_url_path` 로 인코딩하고, 폴더명에서는 경로 구분자만 바꾼다(다른 문자까지 바꾸면 이미 올린 폴더와 어긋난다). `tests/test_github_path_encoding.py`·`tests/test_push_review_paths.py` 가 고정 |
| 태그 이름 → 검색 키 | 추측한 키로 검색하면 200 + 빈 목록이라 예외가 없고, 핵심 태그 대조에 쓰면 풀이 기록이 버려진다 | 추천은 저장된 태그 이름을 `CORE_TAGS` 의 이름·key 와 직접 대조한다. `tests/test_recommend_core_tags.py` 가 고정 |
| solved.ac 조회 실패의 자리표시 | 자리표시 메타를 저장하면 그 행이 다음 조회의 캐시가 되어 복구 뒤에도 남고, 통계와 추천에서 그 문제가 빠진다 | 제목 형식으로 알아보고 캐시로 치지 않는다. 복구되면 과거 행도 고친다. `tests/test_problem_metadata_recovery.py` 가 고정 |
| 상류 장애의 상태코드 | 연결 실패를 400 으로 내거나, 5xx·429 응답의 안내 문구를 먼저 읽어 400 으로 내면 사용자가 자기 입력을 고치려 한다 | 도달 실패는 `UpstreamUnavailableError`(`ValueError` 상속)로 두고 502 로 낸다. 상태코드를 먼저 본다 |
| 부분 실패 | 사이트나 계정을 차례로 도는 작업에서 첫 실패를 그대로 올리면 뒤의 것까지 처리되지 않는다 | `services/problem_catalog.py` 와 `routes/import_sources.py` 가 하나씩 격리한다. `tests/test_problem_catalog.py`·`tests/test_import_sources_route.py` 가 고정 |
| `exit_code -1` | 실행기는 시간 초과와 실행 환경 없음에 `-1` 을 주는데, SIGHUP 으로 죽은 프로그램도 `-1` 이다 | `getSampleVerdict` 는 stderr 가 `executor/runner.py` 의 `[…]` 마커로 시작할 때만 시간 초과·실행 불가로 본다. 마커 문구를 바꾸면 양쪽을 함께 바꾼다 |
| 분할 손잡이 | 위치를 px 로 저장하면 다른 창 크기에서 패널이 화면 밖으로 나간다. CodeMirror 는 패널 크기 변화를 감지하지 않는다 | `attachPaneSplitter` 가 % 를 저장하고, `handleResize` 에서 `refresh()` 를 부른다. 최소 크기는 CSS `clamp()` 가 지키고 JS 는 같은 토큰을 읽는다 |
| 저장 시각 | 저장값은 UTC 인데 오프셋 없는 옛 행이 있다. 현지 시각으로 읽으면 제출 일자와 복습 날짜가 밀린다 | 오프셋 없는 값은 UTC 로 읽는다(`timestamps.parse_stored`, `time-format.js` 의 `parseStoredTime`). `tests/test_stored_timestamps.py` 가 파이썬 쪽을 고정 |

---

## 환경변수
전체 목록은 [README](./README.md#환경변수-전체-목록), 값 템플릿과 제공자별 설정 예시는 `.env.example` 참조.
