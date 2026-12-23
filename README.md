# 알고리즘 코드 리뷰 & 문제 추천

백준, Codeforces, LeetCode 풀이 코드를 AI로 리뷰하고, 쌓인 기록에서 약한 태그를 찾아 문제를 추천하는 웹앱입니다.

```bash
pip install -U -r requirements.txt
python -m uvicorn server:application --reload --port 8080
```

`.env.example` 을 `.env` 로 복사해 `OPENAI_API_KEY` 를 채운 뒤 실행하고 `http://localhost:8080` 을 엽니다. 자세한 절차는 아래 「로컬 실행」에 있습니다.

현재 지원 범위:
- `BOJ`: 코드 리뷰, 문제 추천, 통계, BaekjoonHub 저장소 import, 인앱 문제 뷰어
- `Codeforces`: 코드 리뷰, 문제 추천, 통계, 제출 기록 import, 인앱 문제 뷰어
- `LeetCode`: 코드 리뷰(알고리즘 + Database/SQL), 문제 추천, 통계, 제출 기록 import, 인앱 문제 뷰어

## 주요 기능

- **메뉴와 찾기**
  - 메뉴는 왼쪽에 있습니다. 코드를 쓰는 화면과 중간 폭에서는 아이콘만 남고, 좁은 화면에서는 위 줄의 버튼으로 엽니다. 밝은 화면과 어두운 화면을 메뉴 아래에서 바꿉니다.
  - **찾기**: 메뉴의 찾기 칸이나 `/`, `Ctrl+K`(`⌘K`)로 엽니다. 문제, 태그, 내 기록, 화면을 한 칸에서 찾습니다. `골드 dp`, `g3 최단`, `codeforces 1400` 처럼 사이트와 난이도를 섞어 써도 됩니다. 문제를 고르면 뷰어로 열리고, 기록을 고르면 리뷰 기록 창이 열립니다. 목록에 없는 번호(어제 올라온 문제, LeetCode 유료 문제)는 그 사이트에서 바로 찾습니다.
- **홈**
  - 앱을 열면 처음 보이는 화면입니다. 추천에서 고른 오늘 풀 문제 하나, 사이트별 푼 문제 수와 평균 난이도, 이번 주 제출 수와 연속 제출일을 보여주고, 최근 1년의 제출을 하루 한 칸인 달력으로 그립니다. 날짜는 보는 사람의 시간대 기준입니다. 리뷰를 기다리는 문제가 있으면 제목 옆에 그 수가 보입니다.
  - **복습할 문제**: 리뷰에 낸 문제를 1일 뒤, 그 복습에서 7일 뒤, 다시 30일 뒤에 보여줍니다. 가져온 기록도 원래 푼 날이 아니라 리뷰에 낸 날부터 셉니다. 다시 풀어 리뷰하거나 `복습함`을 누르면 다음 간격으로 넘어갑니다. 30일 넘게 밀린 문제는 보여주지 않습니다.
  - **이어서 풀기**: 임시 저장만 하고 아직 끝내지 않은 코드를 최근 저장 순으로 10개까지 보여줍니다. 누르면 그 코드가 든 뷰어가 열립니다. 리뷰한 뒤 더 고치지 않은 코드는 빠집니다. 언어별 풀이로 쓰던 코드는 그 언어의 풀이로 저장해야 빠집니다.
  - **다시 풀어볼 문제**: 최신 판정이 비효율적인 문제를 오래된 순으로 5개 보여줍니다. **최근 리뷰**는 최근 5문제이고, 누르면 리뷰 기록 창이 열립니다.
- **문제**
  - 세 사이트의 문제 약 4만 9천 개(LeetCode 유료 문제 제외)를 DB 에 모아 두고 사이트, 난이도, 태그, 푼 문제인지로 거릅니다. 태그는 사이트마다 이름이 다른 같은 분야를 한 이름으로 묶었습니다.
  - 많이 푼 문제부터 사이트를 번갈아 보입니다. 표에서 내 최신 판정을 함께 보고, `하나 뽑기`로 지금 조건에 맞는 문제 하나를 무작위로 엽니다.
  - 새 문제는 앱을 열 때 확인합니다. 확인한 지 일주일이 지난 사이트만 읽고, 이미 있는 문제는 바뀐 값만 고칩니다. 백준은 저장된 가장 큰 번호에서 250번 앞까지만 다시 읽습니다. 처음 한 번은 직접 모읍니다(아래 「문제 목록 처음 모으기」).
- **화면 주소**
  - 보고 있는 탭이 주소(`#history` 등)에 남습니다. 새로고침해도 그 탭이 열리고, 뒤로 가기로 이전 탭에 돌아갑니다. 창이 열려 있으면 뒤로 가기가 그 창도 닫습니다. 이전 탭이 없으면 앱을 떠납니다. 어느 쪽이든 문제 뷰어에 쓰던 코드는 임시 저장됩니다. 다만 앱을 떠날 때는 한글이 많은 긴 코드(64KB 초과)의 마지막 변경이 저장되지 않을 수 있습니다.
- **코드 리뷰**
  - BOJ, Codeforces, LeetCode 문제 번호와 코드를 입력하면 AI가 시간복잡도, 공간복잡도, 효율성, 개선점, 강점/약점을 분석합니다.
  - LeetCode 는 번호(`175`), slug(`two-sum`), 문제 URL 중 아무거나 입력합니다. 언어를 `MySQL` 로 두면(SQL 은 자동 감지됨) 결과 집합 정확성, 조인/서브쿼리 선택, 스캔 비용 관점의 SQL 쿼리 리뷰로 분석합니다.
  - 왼쪽에 코드, 오른쪽에 리뷰가 보입니다. 문제 번호를 넣으면 문제 이름과 난이도, 그 문제의 지난 리뷰가 회차별로 보입니다. `예제 실행`으로 분석 전에 공개 예제를 돌려 볼 수 있습니다(실행할 수 있는 언어는 문제 뷰어와 같습니다).
  - 다른 문제에서 받은 비슷한 지적이 있으면 고칠 점 아래 `전에도 받은 지적`에 문제와 날짜를 보여 줍니다. 뜻이 비슷한 문장을 임베딩으로 찾으며, 가독성 지적은 뺍니다. `OPENAI_EMBEDDING_MODEL` 을 설정해야 나옵니다.
  - 문제 뷰어에서 리뷰로 넘어오면 그 문제를 푼 시간이 리뷰 기록에 함께 남습니다. 보내기 전에 뺄 수 있습니다.
  - 리뷰 결과는 GitHub 저장소에 코드 + README(리뷰 섹션 포함)로 push 할 수 있습니다.
- **리뷰 없이 먼저 등록하고 나중에 AI 리뷰**
  - LLM 토큰이 없어 리뷰가 실패해도 코드와 문제 정보만으로 GitHub에 올릴 수 있습니다(`리뷰 대기` 상태로 기록).
  - 나중에 '기록' 탭에서 AI 리뷰를 실행하면 같은 기록이 채워지고(제출 회차는 늘지 않음) README의 리뷰 섹션도 갱신됩니다.
  - 대기 상태는 태그 통계에 섞이지 않고, 실제 리뷰가 채워질 때 처음 집계됩니다.
- **인앱 문제 뷰어 (백준, Codeforces, LeetCode)**
  - 문제를 앱 내에서 바로 보고, 한국어가 아닌 본문은 한국어로 번역해 보여 줍니다. Codeforces 와 LeetCode 는 모든 문제를 번역합니다. 백준은 외국어 문제만 번역하고 한국어 문제는 원문을 그대로 보여 줍니다. 백준은 시간 제한, 메모리 제한과 힌트, 제한 섹션도 함께 표시합니다.
  - 백준 문제의 언어는 수식, 코드, 숫자, 변수 이름을 뺀 글자 중 한글 비율로 판정합니다. 번역할 때도 수식과 그림, 코드는 원문대로 두고, 예제 입출력은 번역기에 보내지 않습니다.
  - 한 번 연 문제의 본문과 번역은 DB 에 90일 동안 저장해 다시 열 때 바로 보여 줍니다. 번역에 실패하면 원문을 보여 주고, 1분 뒤부터 다시 열면 번역을 다시 시도합니다.
  - 백준과 Codeforces 는 예제 입출력 직접 실행 (Python / C++ / Go / Rust) 을 지원합니다. 결과는 통과 / 출력 불일치 / 런타임 오류(exit 코드) / 컴파일 오류 / 시간 초과 / 실행 불가(실행 환경 없음)로 표시되고, stderr(트레이스백, 컴파일러 메시지)는 부분 출력과 함께 별도 블록에 보입니다(통과한 케이스는 접힘). LeetCode 는 **LeetCode 채점기**로 예제 실행(Python 3 / C++ / Go / Rust / MySQL 전부, 기대 출력은 LeetCode 가 계산)과 **실제 제출**(`LeetCode 에 제출` 버튼을 누르면 Accepted/오답, 통과 케이스 수, 실행 시간, 제출 기록 링크를 보여 줌)을 지원합니다. 커스텀 예제는 입력만(인자당 한 줄) 넣습니다. 유료 문제는 본문 없이 링크만 보여줍니다. Database 문제는 에디터 언어가 MySQL 로 시작합니다. LeetCode 문제를 처음 열면 에디터에 LeetCode 공식 코드 스텁(Database 문제는 SQL 주석 한 줄)이 채워지고, 언어를 바꾸면 그 언어 스텁으로 바뀝니다. 임시 저장본이 있으면 스텁 대신 그 코드가 복원되며, 손대지 않은 스텁은 저장되거나 제출되지 않습니다.
  - 뷰어는 메뉴를 뺀 화면 전체로 열립니다. 왼쪽 탭에서 문제, 힌트, 질문, 메모, 지난 제출을 오갑니다. 문제문과 에디터 사이, 에디터와 실행 결과 사이의 손잡이를 끌거나(포커스 후 화살표 키, 더블클릭은 기본값) 칸 크기를 바꿀 수 있고, 비율은 브라우저에 저장됩니다. 좁은 화면(860px 이하)에서는 한 열이고 손잡이가 없습니다.
  - 코드를 쓰는 창이라 `Esc` 로는 닫히지 않습니다 (닫기는 ✕ 버튼). 에디터 안에서 `Esc` 는 포커스만 빼냅니다.
  - 문제를 열면 풀이 시간을 잽니다. 멈추거나 처음부터 다시 잴 수 있고, 닫았다 다시 열면 이어서 잽니다. 시간은 브라우저에 저장됩니다.
  - **힌트**는 접근 방향, 핵심 아이디어, 풀이 순서의 세 단계이고 누를 때마다 한 단계씩 보입니다. 받은 힌트는 저장되어 다시 열어도 그대로 보입니다.
  - **질문** 탭에서 그 문제에 대해 묻고 답을 받습니다(힌트, 풀이 방향, 반례 등, `Ctrl+Enter` 로 보내기). '에디터 코드 함께 보내기'를 켜면 작성 중인 코드도 함께 보냅니다. 같은 창 안에서는 앞선 문답을 이어 받고, 다른 문제를 열면 대화가 새로 시작됩니다. 답 위에 답한 모델 이름이 표시됩니다(Claude 구독 토큰이 설정돼 있으면 Claude, 없거나 실패하면 설정된 OpenAI 호환 모델).
- **연습장**
  - 왼쪽 메뉴나 문제 뷰어 머리줄의 `연습장` 버튼으로 여는 창에서, 풀이와 별개로 코드 조각을 입력값(stdin)과 함께 실행해 봅니다(Python 3 / C++ / Go / Rust). `itertools.combinations` 처럼 라이브러리가 어떻게 동작하는지 바로 확인할 때 씁니다.
  - 결과는 정상 종료 / 런타임 오류(exit 코드) / 컴파일 오류 / 시간 초과 / 실행 불가와 실행 시간, 출력(stdout), 오류 출력(stderr)으로 보입니다.
  - 창은 뒤 화면을 막지 않아 문제문, 풀이 에디터와 함께 쓸 수 있습니다. 머리 줄을 끌어 옮기고 오른쪽 아래 모서리로 크기를 바꿉니다. 닫아도 코드, 입력, 결과가 남고, 새로고침하면 사라집니다(서버에 저장하지 않음). `Esc` 로는 닫히지 않습니다(닫기는 ✕ 버튼).
- **코드 임시 저장**
  - 문제 뷰어 에디터에서 작성 중인 코드가 서버에 자동 저장됩니다(입력이 멎으면 1.5초 뒤, 계속 입력해도 5초마다).
  - 코드 리뷰 탭의 코드도 입력이 멎으면 저장됩니다. 저장본은 하나이고, 다음에 열면 자동으로 채우지 않고 `불러오기`와 `지우기`를 고르게 합니다. 리뷰를 마치면 지워집니다.
  - 창을 닫거나 새로고침해도 같은 문제를 다시 열면 코드와 언어 선택이 복원됩니다. 임시 저장본은 문제마다 따로 남습니다.
  - 문제 뷰어의 `저장` 버튼으로 즉시 저장할 수 있고, 에디터를 비우면 그 임시 저장본도 지워집니다.
- **언어별 풀이**
  - 리뷰한 문제를 다른 언어로 직접 다시 풀어 기록합니다. 리뷰 기록 창의 `언어별 풀이` 칸에서 언어를 고르고 `이 언어로 풀기`를 누르면 문제 뷰어가 그 언어로 고정된 채 열립니다. 원래 풀이 언어는 고를 수 없습니다.
  - 예제를 실행해 보고 `풀이 저장`을 누르면 그 언어의 풀이로 저장됩니다. 언어마다 최신 1개만 남고, 다시 저장하면 덮어씁니다. 예제 통과 여부는 저장하지 않습니다.
  - 작성 중인 코드는 언어마다 따로 임시 저장됩니다. 리뷰 기록 창의 `이어서 풀기`나 뷰어의 언어 칩으로 저장한 풀이를 다시 열 수 있습니다.
  - `저장소에 올리기`를 누르면 리뷰 업로드와 같은 GitHub 문제 폴더에 그 언어 확장자의 코드 파일(예: `1260.cpp`)만 올립니다. 리뷰를 아직 올리지 않았으면 코드 파일만 든 폴더가 새로 생깁니다. README 는 건드리지 않습니다.
- **기록 import**
  - `BaekjoonHub GitHub` 저장소 import
  - `Codeforces handle` 기반 import
  - `LeetCode 사용자 이름` 기반 import. 세션 쿠키(`LEETCODE_SESSION`)가 있으면 본인 AC 코드까지, 없으면 최근 AC 20개 목록만 가져옵니다.
  - Codeforces 와 LeetCode 는 원래 사이트에서 푼 날짜도 함께 저장하고, 홈의 제출 달력에 그 날짜로 표시합니다. BaekjoonHub 저장소에는 날짜가 없어 백준 기록에는 푼 날짜가 없습니다.
  - 가져올 때 `하루 한 번 자동으로`를 켜면 앱을 열 때 하루에 한 번 그 계정의 새 기록을 가져옵니다. GitHub 저장소가 연결돼 있으면 직접 가져올 때처럼 저장소에도 올라갑니다. `가져오기` 탭에서 끌 수 있습니다.
  - 코드가 있는 기록은 한 번에 5개까지 골라 AI 리뷰를 받을 수 있습니다.
- **지난 제출을 불러와 고쳐서 재제출**
  - 효율성 지적을 받은 코드를 리뷰 폼으로 다시 불러와 수정하고 재제출합니다. 새 제출은 회차로 쌓이고 과거 회차는 그대로 남습니다.
  - 코드 리뷰 탭의 `지난 코드 불러오기`(입력한 문제의 최신 회차)나 지난 회차의 `이 코드 불러오기`, 리뷰 기록 창의 `이 코드로 다시 풀기`(원하는 회차)로 들어갑니다.
  - 코드, 언어, 문제 번호, 문제 설명이 함께 복원됩니다.
- **리뷰 기록 조회**
  - 문제마다 한 줄인 표이고, 여러 번 낸 문제는 줄을 펼치면 회차별 날짜, 복잡도, 판정이 나옵니다. 누르면 기록 창에서 상세 피드백을 봅니다.
  - 판정과 즐겨찾기는 위 탭으로, 플랫폼, 난이도, 태그는 표 위에서 거릅니다. 문제마다 메모를 남기고 즐겨찾기로 표시합니다.
  - 두 번 이상 제출한 문제는 이전 회차의 코드와 줄 단위로 비교합니다.
- **통계 / 리포트**
  - BOJ / Codeforces / LeetCode 플랫폼 전환 탭 제공
  - 난이도별 푼 문제 수를 도넛과 숫자표로, 달마다와 주마다 푼 문제 수와 난이도 변화를 그래프로 보여줍니다. 푼 문제는 리뷰와 가져온 기록을 합쳐 문제마다 한 번만 셉니다.
  - 자주 막히는 태그는 비효율 비율이 높은 순서로 보이고, 태그를 누르면 그 태그의 리뷰 기록으로 갑니다.
  - **반복되는 약점**: 리뷰의 '개선할 점'을 시간 복잡도, 경계 조건 같은 유형으로 묶어 문제 수로 보여줍니다. AI 를 쓰지 않고 낱말로 나눕니다.
  - 종합 리포트는 만들 때마다 저장됩니다. 날짜로 골라 다시 보고, 두 리포트를 나란히 비교하고, 리포트의 약한 분야로 바로 추천받을 수 있습니다.
- **문제 추천**
  - 코딩 테스트 단골 분야(구현, DP, 그래프, 이분 탐색 등 플랫폼마다 20~30개) 중 약한 태그 3개를 골라, 태그마다 쉬운 쪽 1문제와 어려운 쪽 2문제를 추천합니다. 약한 정도는 지금 수준 근처에서 푼 문제 수(백준은 평균 티어 −3 이상만 셉니다), 비효율 판정 비율, 마지막 기록 이후 경과일로 매기고, 아직 안 푼 분야도 후보에 들어갑니다. 결과는 태그마다 줄을 나눠, 태그 이름과 고른 이유 아래에 그 태그의 문제를 놓습니다.
  - 안 푼 문제가 없는 태그는 건너뛰고 다음 약한 태그로 넘어갑니다(최대 6개까지 시도).
  - 난이도는 기본이 '자동'(평균 −1 ~ +5, 백준 티어 기준)이고, 최소~최대 드롭다운으로 직접 고르면 그 범위의 아래 절반에서 1문제, 위 절반에서 2문제를 고릅니다. 범위 안에 추천할 문제가 없으면 범위를 넓히라고 안내합니다.
  - 분야를 직접 고르면 그 분야에서만 추천합니다. 추천받은 문제에 `너무 쉬움`, `너무 어려움`, `관심 없음`을 남기면 그 문제는 다시 추천하지 않고, 난이도 반응은 '자동' 난이도를 최대 3단계 옮깁니다.
  - **저장한 문제**: 추천 카드, 문제 표, 문제 뷰어에서 나중에 풀려고 담아 둔 문제입니다. 그 문제를 리뷰하면 목록에서 빠집니다.
  - BOJ / Codeforces / LeetCode 각각 지원 (LeetCode 는 Easy/Medium/Hard 3단계, SQL 문제는 `Database` 태그로 묶임)

## 문제 목록 처음 모으기

문제 화면, 찾기, 추천은 DB 의 문제 목록을 읽는다. 처음 한 번은 목록 전체를 직접 모은다.

```bash
python problem_catalog.py
```

- 표는 앱이 시작할 때 만든다. 새 DB 라면 서버를 한 번 띄운 뒤에 실행한다.
- 백준은 요청 하나에 50문제이고 solved.ac 호출 한도가 있어 십 분 넘게 걸린다. Codeforces 와 LeetCode 는 금방 끝난다. 백준은 중간에 끊겨도 다시 실행하면 이어서 읽는다.
- 실행하지 않아도 앱을 열 때마다 조금씩 모은다(백준은 한 번에 최대 2,000문제). 그동안은 모은 문제만 보인다.
- 백준은 `SOLVED_AC_CLIENT_ID`, `SOLVED_AC_CLIENT_SECRET` 이 필요하다. Codeforces 와 LeetCode 는 키가 필요 없다.

## 기존 기록의 문제 설명 백필

일부 과거 기록은 `problem_statement` 가 비어 있다. 남아 있는 소스에서 되살린다.

```bash
python backfill_statements.py                    # 전체 dry-run (아무것도 쓰지 않음)
python backfill_statements.py --platform boj      # BOJ 만
python backfill_statements.py --limit 10          # 앞 10건만 시험
python backfill_statements.py --apply             # 실제 기록
```

- BOJ (`--platform boj`): GitHub 저장소 README 에서 되살린다. GitHub 에 push 했던 문제만 복구된다(acmicpc.net 은 재수집하지 않는다).
- CF (`--platform codeforces`): codeforces.com 에서 다시 수집한다.
- LeetCode: 지원하지 않는다(리뷰 시점에 본문을 바로 받아온다).

이미 값이 있는 행은 덮어쓰지 않고, 수집 실패 문자열은 저장하지 않는다. 백필 대상 시기에는 사용자가
붙여 넣은 원문이 저장되지 않았으므로 복구 대상이 아니다(현재는 `/api/review` 가 그 원문을 저장한다).

## 로컬 실행

### 1. 요구사항

- Python 3.13
- OpenAI API 키

### 2. 가상환경

맨 위의 설치와 실행 명령은 아래처럼 가상환경을 켠 뒤에 실행합니다. 포트 8080 은 CORS 기본 허용 출처, 컨테이너 포트와 같습니다.

```bash
git clone https://github.com/SIDED00R/algo-review.git
cd algo-review

python -m venv venv

# Windows
.\venv\Scripts\activate

# macOS / Linux
source venv/bin/activate
```

헬스체크: `GET /health` 는 `{"status": "ok", "db": "ok"|"unavailable"}` 를 돌려줍니다(상태코드는 항상 200, 온디맨드 DB 정지와 무관).

### 3. 선택 환경변수

선택 항목(GitHub OAuth, Codeforces import, CORS, PostgreSQL 등)과 기본값은 `.env.example` 과 아래 「환경변수 전체 목록」에 있습니다.

### 4. 테스트 / 린트 (개발)

```bash
pip install -U -r requirements-dev.txt
pytest                       # 전체 테스트 (기본 SQLite)
ruff check .                 # 린트
ruff format --check .        # 포맷 검사
python scripts/check_js.py   # JS 구문, 전역 충돌, index.html 로드 누락 검사
npm ci && npm run lint       # JS 포맷과 린트 (prettier, eslint)
```

CI([.github/workflows/deploy.yml](.github/workflows/deploy.yml))는 PR 과 push 마다 lint(`ruff check`, `ruff format --check`), lint-js(`check_js.py`, `npm run lint`), test(SQLite 와 PostgreSQL 두 방언)를 돌리고, 셋이 통과해야 배포한다. deploy(두 서비스) 뒤에 smoke(서비스별 `/health`, `/run` 확인)와 verify-execute(운영 앱의 예제 실행 확인)가 이어지며, 이 셋은 PR 이 아닌 main 실행에서만 돈다.

## Codeforces 관련 주의사항

- CF 문제 본문은 공식 API가 제공하지 않으므로 크롤링으로 가져옵니다.
  - 실패 시 리뷰 화면의 `문제 설명` 입력칸에 직접 붙여 넣어도 됩니다.
- CF 소스코드 import는 본인 계정 API Key / Secret이 필요합니다.

## LeetCode 관련 주의사항

- 문제 목록, 본문, 태그는 공개 GraphQL 로 받습니다. 전체 목록(약 4,000문제)은 42회 요청으로 받습니다. 문제 목록에 없는 문제의 정보를 찾거나 LeetCode 문제를 리뷰할 때는 하루 동안 `api_cache` 에 둔 목록을 쓰므로, 하루 첫 요청은 1분 가까이 걸릴 수 있습니다.
- 내 제출 코드 import 는 로그인 세션 쿠키 `LEETCODE_SESSION` 이 필요합니다. 브라우저에서 leetcode.com 로그인 후 개발자 도구의 Application, Cookies 에서 복사해 `.env` 에 두거나 가져오기 폼에 넣습니다. 쿠키는 주기적으로 만료됩니다. 쿠키가 없으면 최근 AC 20개 목록만(코드 없이) 가져옵니다.
- 유료 문제는 본문을 받을 수 없어 리뷰는 제목, 난이도, 태그로만 진행되고, 문제 목록과 추천에서는 제외됩니다.
- 뷰어의 예제 실행과 제출은 이 앱의 실행기가 아니라 **LeetCode 채점기**(웹사이트가 쓰는 비공개 엔드포인트 `interpret_solution`, `submit`)가 합니다. 서버에 설정된 계정 하나로 호출하므로 `LEETCODE_SESSION` 과 `LEETCODE_CSRF_TOKEN`(둘 다 브라우저 쿠키) 이 필요하고, 없으면 401 입니다. 예제 실행은 제출 기록을 남기지 않고, 제출은 계정의 제출 목록에 남습니다.
- 세션 쿠키는 호출마다 LeetCode 가 만료를 **요청 시점 기준 2주 뒤**로 미룬 새 값을 내려 주며, 앱은 그 값을 `api_cache`(`lc:judge-session:v1`)에 저장해 다음 호출에 씁니다. 2주 안에 한 번이라도 쓰면 수동 갱신이 필요 없습니다(채점기 경로에만 해당하고, 제출 기록 가져오기는 저장된 갱신값을 쓰지 않고 폼 입력이나 환경변수 값을 씁니다). 만료돼 401 이 나면 브라우저에서 쿠키를 다시 복사해 환경변수를 갱신하면 됩니다(운영은 시크릿에 새 버전을 넣습니다. 아래 「운영 비밀값」). 저장값이 실패하면 환경변수 값으로 한 번 더 시도하고, DB 를 읽을 수 없으면 환경변수 값만 씁니다. 짧은 시간에 여러 번 부르면 LeetCode 가 429 나 Cloudflare 봇 확인(502)을 돌려줍니다. 잠시 뒤 다시 누르면 됩니다.
- 요청자를 구분하지 않는 프로세스 전역 분당 20회 상한을 둡니다. 비공개 엔드포인트라 LeetCode 쪽 변경으로 언제든 깨질 수 있습니다.

## 배포

### 자동 배포 (CI/CD)

`main` 브랜치에 머지되면 GitHub Actions(`.github/workflows/deploy.yml`)가 Cloud Run 두 서비스(`algo-review`, `algo-executor`)에 자동 배포합니다. 아래 명령들은 수동 배포가 필요할 때 사용합니다.

### Cloud Run (SQLite)

```bash
gcloud run deploy algo-review \
  --source . \
  --region asia-northeast3 \
  --update-env-vars DB_PATH=/tmp/app.db
```

컨테이너는 non-root 로 돌고 `/app` 은 root 소유라 `DB_PATH` 를 쓰기 가능한 경로로 지정하지 않으면 모든 DB 호출이 503 이 된다. 인스턴스가 재생성되면 `/tmp` 의 데이터는 사라진다.

`--set-env-vars` 는 **치환**이다. 이미 떠 있는 `algo-review` 에 쓰면 `EXECUTOR_URL`, `DB_TYPE`, `APPLICATION_URL` 이 함께 지워진다. 값 하나만 더할 때는 `--update-env-vars` 를 쓴다.

### Cloud Run + Cloud SQL (PostgreSQL)

```bash
gcloud run deploy algo-review \
  --source . \
  --region asia-northeast3 \
  --add-cloudsql-instances PROJECT:REGION:INSTANCE
```

첫 기동 때 마이그레이션이 pgvector 확장을 켠다. `DB_USER` 는 확장을 만들 수 있어야 한다(Cloud SQL 에서 `gcloud` 로 만든 사용자는 된다).

필수 환경변수:

```env
OPENAI_API_KEY=...
GOOGLE_CLIENT_ID=...
GOOGLE_CLIENT_SECRET=...
LOGIN_ALLOWED_EMAILS=you@gmail.com
# 서버 공개 https 주소. 구글 로그인, GitHub OAuth 콜백 주소와 쿠키 Secure 판정의 기준
APPLICATION_URL=https://your-cloud-run-url
DB_TYPE=postgres
DB_NAME=boj_review
DB_USER=boj_user
DB_PASSWORD=...
DB_SOCKET=/cloudsql/PROJECT:REGION:INSTANCE
# solved.ac v4 앱. 백준 문제 목록, 문제 메타
SOLVED_AC_CLIENT_ID=...
SOLVED_AC_CLIENT_SECRET=...

# GitHub OAuth (선택)
GITHUB_CLIENT_ID=...
GITHUB_CLIENT_SECRET=...

# CF import (선택)
CODEFORCES_API_KEY=...
CODEFORCES_API_SECRET=...
```

#### 운영 비밀값

운영 서비스는 아래 10개를 평문 환경변수가 아니라 Secret Manager 시크릿으로 읽는다. 평문으로 두면 서비스 설정을 볼 수 있는 누구에게나 값이 보이고, 지난 리비전에도 그대로 남는다.

`DB_PASSWORD`, `OPENAI_API_KEY`, `CLAUDE_CODE_OAUTH_TOKEN`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_SECRET`, `SOLVED_AC_CLIENT_SECRET`, `CODEFORCES_API_KEY`, `CODEFORCES_API_SECRET`, `LEETCODE_SESSION`, `LEETCODE_CSRF_TOKEN`

- 시크릿 이름은 `algo-review-` 뒤에 변수 이름을 소문자로 쓰고 `_` 를 `-` 로 바꾼 것이다(예: `algo-review-leetcode-session`).
- 서비스는 `latest` 버전을 참조하고, 런타임 SA 는 시크릿마다 `roles/secretmanager.secretAccessor` 를 받는다.
- 자동 배포(`gcloud run deploy --source`)는 이 참조를 그대로 둔다.

값을 바꿀 때는 새 버전을 넣고 새 리비전을 띄운다. 떠 있는 인스턴스는 시작할 때 읽은 값을 계속 쓰기 때문이다. 값은 명령 인자로 넘기지 않는다. 인자로 넘기면 gcloud 로컬 로그에 평문으로 남는다. `read -rs` 는 화면과 셸 기록에 값을 남기지 않고, `printf %s` 는 끝 줄바꿈을 붙이지 않는다.

```bash
read -rsp '값: ' VALUE && echo && printf %s "$VALUE" | gcloud secrets versions add algo-review-leetcode-session --data-file=- --project boj-code-review-2024; unset VALUE
```

새 버전이 들어간 것을 본 뒤 리비전을 새로 띄운다. 두 명령을 한꺼번에 붙여 넣으면 `read` 가 둘째 줄을 값으로 읽을 수 있어 블록을 나눴다.

```bash
gcloud run services update algo-review --region asia-northeast3 --project boj-code-review-2024 --update-labels secrets-reloaded=$(date +%Y%m%d%H%M)
```

새 비밀값을 더할 때는 시크릿을 만들고 런타임 SA 에 읽기 권한을 준 뒤 `--update-secrets 변수=시크릿:latest` 로 서비스에 연결한다.

### 실행 전용 서비스 배포

'예제 실행'은 앱이 아니라 격리된 실행 서비스가 담당합니다(이유는 `ARCHITECTURE.md` 보안 경계 1번과 11번).

```bash
gcloud run deploy algo-executor   --source executor   --region asia-northeast3   --no-allow-unauthenticated   --service-account algo-executor-run@PROJECT.iam.gserviceaccount.com   --network executor-net --subnet executor-subnet --vpc-egress all-traffic   --clear-env-vars --memory 512Mi --cpu 1 --concurrency 1 --max-instances 5 --timeout 120
```

1회 구성(서비스 계정, VPC, 권한)은 다음과 같습니다. **실행 SA 에는 어떤 IAM 역할도 부여하지 않습니다.**
제출 코드가 메타데이터 서버에서 토큰을 받아도 할 수 있는 일이 없어야 하기 때문입니다.

```bash
gcloud iam service-accounts create algo-executor-run
gcloud compute networks create executor-net --subnet-mode custom
gcloud compute networks subnets create executor-subnet --network executor-net   --range 10.100.0.0/26 --region asia-northeast3
# 배포 SA 가 서브넷을 쓸 수 있어야 한다
gcloud compute networks subnets add-iam-policy-binding executor-subnet --region asia-northeast3   --member serviceAccount:DEPLOYER@PROJECT.iam.gserviceaccount.com --role roles/compute.networkUser
# 앱만 실행 서비스를 부를 수 있다
gcloud run services add-iam-policy-binding algo-executor --region asia-northeast3   --member serviceAccount:APP_RUNTIME_SA --role roles/run.invoker
# 앱에 실행 서비스 주소를 알려준다
gcloud run services update algo-review --region asia-northeast3   --update-env-vars EXECUTOR_URL=https://algo-executor-....run.app
```

## 프로젝트 구조

```
.
├── server.py               # FastAPI 앱 초기화, 미들웨어와 라우터 등록
├── analyzer.py             # LLM 코드 분석과 응답 파싱
├── recommender.py          # 취약 태그 기반 문제 추천 알고리즘
├── problem_catalog.py      # 세 사이트의 문제 목록 수집 (처음 한 번은 CLI, 그 뒤 일주일마다)
├── problem_query.py        # 찾기 검색어를 사이트, 난이도, 낱말로 나누기
├── problem_tags.py         # 사이트마다 다른 태그를 묶은 공통 태그
├── statement_translator.py # LLM 문제 본문 한국어 번역 (뷰어)
├── similar_weaknesses.py   # 뜻이 비슷한 지난 지적 찾기 (임베딩)
├── platforms.py            # 플랫폼 목록과 이름
├── difficulty_levels.py    # 티어, CF 등급, LeetCode 난이도 표
├── programming_languages.py # 리뷰 언어와 실행 언어 목록
├── review_efficiency.py    # 효율 판정 이름
├── application_metadata.py # 화면이 쓰는 선택지와 등급표
├── llm_client.py           # OpenAI 클라이언트 싱글턴과 응답 가드
├── claude_client.py        # Claude 구독 원샷 호출 (Claude Agent SDK, 도구 없음)
├── claude_gate.py          # 토큰이 있으면 Claude 먼저, 실패하면 OpenAI 호환 경로로
├── login_gate.py           # 운영 구글 로그인 게이트 (세션 쿠키 검증 미들웨어)
├── problem_tutor.py        # 문제 뷰어 질문 답변 (본문, 질문, 앞선 문답으로 답을 만든다)
├── timestamps.py           # 저장 시각 규약
├── markdown_escape.py      # README 리뷰 텍스트의 물결표 한 개 이스케이프 (취소선 방지)
├── backfill_statements.py  # 문제 설명 백필 CLI
├── ARCHITECTURE.md         # 레이어 다이어그램 & 호출관계 문서
├── AGENTS.md               # 코딩 에이전트와 사람이 따르는 규칙 (CLAUDE.md 가 불러온다)
├── CLAUDE.md               # Claude Code 진입점
├── requirements.txt        # Python 의존성
├── requirements-dev.txt    # 개발용 의존성 (pytest, ruff 등)
├── pyproject.toml          # ruff, pytest 설정
├── package.json            # JS 포맷과 린트 도구 (prettier, eslint)
├── eslint.config.mjs       # eslint 설정
├── alembic.ini             # Alembic 설정
├── .env.example            # 환경변수 템플릿
├── Dockerfile              # Cloud Run 컨테이너 이미지 (uvicorn, 8080 포트)
├── .dockerignore
├── .github/workflows/deploy.yml  # main 머지 시 Cloud Run 자동 배포 (prod + executor)
├── LICENSE                 # MIT
│
├── clients/                # 외부 API 클라이언트 (플랫폼별 분리). 파일별 책임은 ARCHITECTURE.md 참조
│
├── config.py               # 환경변수를 읽는 중앙 설정 (pydantic-settings), SQLAlchemy 접속 URL 조립
├── db/                     # DB 레이어 (SQLAlchemy 2.0 ORM). 파일별 책임은 ARCHITECTURE.md 참조
├── migrations/             # Alembic (env.py + versions/)
│
├── routes/                 # FastAPI 라우터 (도메인별 분리). 엔드포인트 목록은 ARCHITECTURE.md 참조
├── executor/               # 실행 전용 서비스 (별도 Cloud Run). 앱 코드와 시크릿 없음
├── scripts/                # JS 정적 검사
│
├── tests/                  # pytest. 상세는 「4. 테스트 / 린트」
│
└── static/
    ├── index.html          # SPA 셸 (화면 8개 + 창 4개)
    ├── icons.svg           # 아이콘 전부. 화면은 여기서만 불러 쓴다
    ├── css/                # 책임별 9개. 색, 크기, 글꼴 값은 tokens.css 한 곳에 둔다
    └── js/                 # UI 기능별 모듈. 파일별 책임은 ARCHITECTURE.md 참조
```

> 파일별 단일 책임, 엔드포인트 목록, 레이어 다이어그램, 호출관계, 보안 경계는
> [ARCHITECTURE.md](./ARCHITECTURE.md)를 참조하세요.

## 기술 스택

- **Backend**: FastAPI + Uvicorn
- **Frontend**: HTML / CSS / Vanilla JS
- **AI**: OpenAI API (코드 리뷰와 리포트: GPT-4o, 문제 번역: GPT-4o-mini). Claude 구독 토큰이 설정돼 있으면 Claude 구독(Claude Agent SDK)을 먼저 쓴다
- **BOJ 데이터**: solved.ac API
- **Codeforces 데이터**: Codeforces API + 크롤링
- **LeetCode 데이터**: LeetCode GraphQL(공개), 내 제출은 세션 쿠키
- **DB**: SQLAlchemy 2.0 ORM + Alembic 마이그레이션, SQLite (로컬) / PostgreSQL + pgvector (배포)
- **배포**: GCP Cloud Run

## 환경변수 전체 목록

| 변수 | 필수 | 설명 |
|------|------|------|
| `OPENAI_API_KEY` | ✅ | AI 코드 리뷰, 리포트와 문제 번역 |
| `GITHUB_CLIENT_ID` | 선택 | GitHub OAuth 앱 Client ID |
| `GITHUB_CLIENT_SECRET` | 선택 | GitHub OAuth 앱 Client Secret |
| `APPLICATION_URL` | 운영 필수 | 서버 공개 https 주소. 구글 로그인과 GitHub OAuth 콜백 주소, 미로그인 `/` 를 보내는 로그인 주소, 쿠키 Secure 판정의 기준이다. 설정하지 않으면 기본값 `http://localhost:8080` 이 쓰인다. Cloud Run 에서 https 주소가 아니면 로그인 게이트가 예외 경로(`/health` 등) 밖의 모든 요청을 503 으로 막는다 |
| `SOLVED_AC_CLIENT_ID` | 백준 기능 필수 | solved.ac v4 앱 Client ID([Backstage](https://backstage.solved.ac/developer/apps)에서 등록). 백준 문제 목록 수집, BaekjoonHub 가져오기와 리뷰의 문제 메타(제목, 티어, 태그) 조회가 쓴다. 없으면 백준 문제 목록이 늘지 않고, 목록에 없는 백준 번호는 열 수 없으며, BaekjoonHub 가져오기는 전부 실패로 끝나고, 리뷰는 자리표시 메타(`문제 N`, Unrated)로 저장된다(나중에 조회가 성공하면 복구) |
| `SOLVED_AC_CLIENT_SECRET` | 백준 기능 필수 | 위 앱의 Client Secret |
| `CODEFORCES_API_KEY` | 선택 | CF 소스코드 import용 |
| `CODEFORCES_API_SECRET` | 선택 | CF 소스코드 import용 |
| `LEETCODE_SESSION` | 선택 | LeetCode 브라우저 로그인 쿠키. 내 제출 코드 import(없으면 최근 AC 목록만, 코드 없음)와 뷰어의 예제 실행과 제출(LeetCode 채점기)에 쓴다 |
| `LEETCODE_CSRF_TOKEN` | 선택 | LeetCode `csrftoken` 쿠키. 뷰어의 예제 실행과 제출에 세션과 함께 필요하다(없으면 401) |
| `OPENAI_MODEL` | 선택 | 사용할 OpenAI 모델. 미설정 시 리뷰와 리포트는 `gpt-4o`, 번역은 `gpt-4o-mini`. 설정하면 리뷰와 번역 모두 이 값으로 대체 |
| `OPENAI_BASE_URL` | 선택 | OpenAI 호환 엔드포인트 URL. 다른 제공자(예: Gemini)로 전환할 때만 지정 |
| `OPENAI_MAX_TOKENS` | 선택 | 리뷰와 번역 응답 최대 토큰 (기본값: 리뷰 `2048`, 번역 `2000`) |
| `OPENAI_REPORT_MAX_TOKENS` | 선택 | 종합 리포트 응답 최대 토큰 (기본값: `1024`) |
| `OPENAI_TEMPERATURE` | 선택 | 문제 번역 temperature (기본값: `0.3`) |
| `OPENAI_EMBEDDING_MODEL` | 선택 | 비슷한 지난 지적을 찾는 임베딩 모델. 설정하지 않으면 찾지 않는다. 같은 지적으로 볼 거리는 `gemini-embedding-2` 에 맞췄다 |
| `OPENAI_TIMEOUT_SECONDS` | 선택 | LLM 호출(리뷰, 리포트, 번역, 임베딩) 공통 타임아웃(초) (기본값: `15`) |
| `OPENAI_MAX_RETRIES` | 선택 | LLM 호출 재시도 횟수 (기본값: `1`) |
| `GOOGLE_CLIENT_ID` | 운영 필수 | 구글 로그인 OAuth 클라이언트 ID(웹 애플리케이션, 리디렉션 URI `<APPLICATION_URL>/auth/google/callback`) |
| `GOOGLE_CLIENT_SECRET` | 운영 필수 | 구글 로그인 OAuth 클라이언트 보안 비밀. 세션 쿠키 서명 키도 여기서 파생한다. 바꾸면 모든 로그인이 풀린다 |
| `LOGIN_ALLOWED_EMAILS` | 운영 필수 | 로그인을 허용할 구글 이메일(쉼표 구분). 위 셋이 모두 있어야 로그인이 켜진다. 로컬에서 비우면 로그인 없이 열리고, Cloud Run 에서 비면 모든 요청이 503 으로 막힌다 |
| `CLAUDE_CODE_OAUTH_TOKEN` | 선택 | `claude setup-token` 으로 발급한 Claude 구독 장기 토큰. 설정하면 모든 LLM 호출이 Claude 를 먼저 쓰고, 실패하면(사용량 한도, 토큰 만료 등) OpenAI 호환 경로로 넘어간다. 서비스에 들어올 수 있는 누구의 요청이든 이 구독으로 처리된다 |
| `CLAUDE_MODEL` | 선택 | Claude CLI 모델 별칭(`sonnet`, `opus` 등). 비우면 구독 계정의 기본 모델 |
| `EXECUTOR_URL` | 선택 | 격리된 실행 전용 서비스(`executor/`)의 URL. `/api/execute` 는 이 서비스로 위임한다. 비워 두면 403 이다 |
| `CORS_ORIGINS` | 선택 | 허용 CORS 출처 (기본값: `http://localhost:8080`) |
| `DATABASE_URL` | 선택 | SQLAlchemy 접속 URL 직접 지정 (설정 시 아래 `DB_*` 무시) |
| `DB_TYPE` | 선택 | `postgres` 설정 시 PostgreSQL 사용 (기본: SQLite) |
| `DB_PATH` | 선택 | SQLite 파일 경로 (기본값: 프로젝트 루트 `coding_recommend.db`) |
| `DB_NAME` | 선택 | PostgreSQL DB 이름 |
| `DB_USER` | 선택 | PostgreSQL 사용자 |
| `DB_PASSWORD` | 선택 | PostgreSQL 비밀번호 |
| `DB_HOST` | 선택 | PostgreSQL 호스트 |
| `DB_PORT` | 선택 | PostgreSQL 포트 |
| `DB_SOCKET` | 선택 | Cloud SQL Unix socket 경로 |

## 라이선스

MIT
