import json
import logging
import re

from claude_gate import ask_claude
from config import settings
from llm_client import get_choice_text, get_client, require_choice
from platforms import PLATFORM_LABELS, build_unsupported_platform_error

logger = logging.getLogger("uvicorn.error")

GPT_MODEL = settings.openai_model or "gpt-4o"
_MAX_TOKENS_REVIEW = settings.openai_max_tokens or 2048
_MAX_TOKENS_REPORT = settings.openai_report_max_tokens
_MAX_STATEMENT_CHARACTERS = 2000
# 리포트에 싣는 개선할 점 — 유형마다 최근 것 몇 개를, 문장마다 이만큼만.
_REPORT_EXAMPLES_PER_TYPE = 3
_REPORT_EXAMPLE_CHARACTERS = 200
# clients.solved_ac.get_problem_statement 가 붙이는 예제 머리. 라벨이 바뀌면 글자 단위로 자른다.
_SAMPLE_HEAD = "\n\n【예제 입력 "

# 언어 select 값과 LeetCode 언어명(mysql·mssql·postgresql·oraclesql) 모두 "sql" 을 포함한다.
_SQL_LANGUAGE_RE = re.compile(r"sql", re.I)
# 코드 펜스의 언어 힌트. 모르는 언어는 힌트 없이 보낸다.
_FENCE_HINTS = (
    ("sql", "sql"),
    ("python", "python"),
    ("pypy", "python"),
    ("c++", "cpp"),
    ("java", "java"),
    ("kotlin", "kotlin"),
    ("rust", "rust"),
    ("go", "go"),
)


def is_sql_language(language: str) -> bool:
    return bool(_SQL_LANGUAGE_RE.search(language or ""))


def _get_fence_hint(language: str) -> str:
    lowered = (language or "").lower()
    return next((hint for marker, hint in _FENCE_HINTS if marker in lowered), "")


_SYSTEM_PROMPT_ALGORITHM = """당신은 알고리즘 코드 리뷰 전문가입니다.
주어진 경쟁 프로그래밍 문제와 사용자의 풀이 코드를 분석하여 구체적이고 교육적인 피드백을 제공합니다.
모든 응답은 반드시 한국어로 작성하세요. JSON 형식으로만 응답하세요.
수식은 LaTeX 없이 일반 텍스트로 적으세요 (예: $O(N \\log N)$ 이 아니라 O(N log N))."""

_SYSTEM_PROMPT_SQL = """당신은 SQL 쿼리 리뷰 전문가입니다.
주어진 SQL 문제(테이블 스키마와 요구 결과)와 사용자의 쿼리를 분석하여 구체적이고 교육적인 피드백을 제공합니다.
모든 응답은 반드시 한국어로 작성하세요. JSON 형식으로만 응답하세요."""

_INSTRUCTIONS_ALGORITHM = """## 분석 지시사항
1. 시간복잡도/공간복잡도 분석
2. 이 문제 난이도와 태그에 비해 풀이가 효율적인지 판단
3. 더 적합한 알고리즘이 있다면 구체적으로 제안 (예: "O(N²) DP인데 O(N log N) 정렬+이분탐색으로 풀 수 있음")
4. 코드 품질 전반 평가 (가독성, 변수명, 엣지케이스 처리 등)
5. 코드가 틀린 답을 낸다고 쓰기 전에 직접 확인하세요. 반례 입력을 하나 골라 문제 정의대로 올바른 답을 구하고,
   코드를 그 입력으로 따라가 다른 답이 나오는지 봅니다. 확인한 반례(입력, 올바른 답, 코드의 답)를 weaknesses 에
   함께 적고, 확인하지 못했으면 정확성 문제를 쓰지 마세요. 수식을 변형했다면 작은 값을 넣어 변형 전후가 같은지 검산하세요.
6. 예제 출력은 가능한 답 중 하나일 수 있습니다. 답이 여러 개 허용되는 문제(스페셜 저지 등)에서는
   출력이 예제와 달라도 문제 조건을 만족하면 맞는 답입니다.

다음 JSON 형식으로 응답하세요. 모든 텍스트는 반드시 한국어로 작성하세요:
{
  "efficiency": "good 또는 ok 또는 poor",
  "complexity": "분석된 시간복잡도 (예: O(N log N))",
  "space_complexity": "분석된 공간복잡도 (예: O(N))",
  "better_algorithm": "더 적합한 알고리즘 설명 (한국어) 또는 null",
  "feedback": "전체 피드백 (한국어, 마크다운 사용 가능, 300자 이상)",
  "strengths": ["잘한 점1 (한국어)", "잘한 점2 (한국어)"],
  "weaknesses": ["부족한 점1 (한국어)", "부족한 점2 (한국어)"]
}

efficiency 기준 (효율만 판정합니다. 정확성 지적은 efficiency 에 반영하지 마세요):
- good: 최적이거나 거의 최적에 가까운 풀이
- ok: 통과는 하지만 더 나은 방법이 있는 풀이
- poor: 비효율적이거나 알고리즘 선택이 부적합한 풀이"""

_INSTRUCTIONS_SQL = """## 분석 지시사항
1. 요구한 결과 집합을 정확히 내는지 (NULL 처리, 중복 제거, 정렬, 경계 조건)
2. 조인·서브쿼리·윈도우 함수·CTE 선택이 문제에 적절한지
3. 인덱스 활용과 스캔 범위 관점에서 비용이 큰 부분이 있는지 (불필요한 서브쿼리 반복, 함수 적용된 조건 등)
4. 쿼리 가독성 전반 (별칭, 들여쓰기, 불필요한 중첩)

다음 JSON 형식으로 응답하세요. 모든 텍스트는 반드시 한국어로 작성하세요:
{
  "efficiency": "good 또는 ok 또는 poor",
  "complexity": "실행 계획 관점 요약 (예: Employee 전체 스캔 1회 + 해시 조인)",
  "space_complexity": "추가 메모리 관점 요약 (예: 부서별 GROUP BY 해시 테이블)",
  "better_algorithm": "더 나은 쿼리 작성법 설명 (한국어) 또는 null",
  "feedback": "전체 피드백 (한국어, 마크다운 사용 가능, 300자 이상)",
  "strengths": ["잘한 점1 (한국어)", "잘한 점2 (한국어)"],
  "weaknesses": ["부족한 점1 (한국어)", "부족한 점2 (한국어)"]
}

efficiency 기준:
- good: 결과가 정확하고 불필요한 스캔·중첩이 없는 쿼리
- ok: 통과는 하지만 더 나은 작성법이 있는 쿼리
- poor: 결과가 틀리거나 비용이 큰 방식으로 작성된 쿼리"""


# JSON 의 유효한 이스케이프 하나, 또는 그 밖의 백슬래시 하나.
_ESCAPE_OR_STRAY_BACKSLASH = re.compile(r'\\(?:["\\/bfnrt]|u[0-9a-fA-F]{4})|\\')
# 본문 전체를 감싼 코드 펜스. Claude 경로(claude_client)는 JSON 모드 없이 부르므로 답을
# ```json … ``` 로 감싸 줄 때가 있다.
_WHOLE_CODE_FENCE = re.compile(r"^```[A-Za-z]*[ \t]*\n(.*)\n```$", re.S)


def _escape_stray_backslashes(raw: str) -> str:
    r"""유효한 이스케이프는 남기고 나머지 백슬래시만 이중화한다.

    LLM 이 문자열 값에 LaTeX 를 적으면 `$O(N \log N)$` 처럼 이스케이프되지 않은
    백슬래시가 들어간다 — JSON 에서 `\l` 은 유효한 이스케이프가 아니다.
    """
    return _ESCAPE_OR_STRAY_BACKSLASH.sub(lambda match: match.group(0) if len(match.group(0)) > 1 else "\\\\", raw)


def parse_review_json(raw: str) -> dict:
    """LLM 응답 본문을 dict 로 읽는다. 본문 전체를 감싼 코드 펜스는 벗긴다.
    실패하면 백슬래시를 복구해 한 번 더 시도한다."""
    fenced = _WHOLE_CODE_FENCE.match(raw.strip())
    if fenced:
        raw = fenced.group(1)
    try:
        return json.loads(raw)
    except json.JSONDecodeError:
        pass  # 백슬래시를 고쳐 아래에서 다시 읽는다
    try:
        return json.loads(_escape_stray_backslashes(raw))
    except json.JSONDecodeError as e:
        # JSONDecodeError 는 ValueError 의 서브클래스다. 라우터의 '사용자용 안내'
        # 분기는 ValueError 메시지를 그대로 노출한다.
        raise ValueError("AI 응답을 JSON 으로 해석하지 못했습니다. 모델 설정(OPENAI_MODEL)을 확인해주세요.") from e


_STRING_FIELDS = ("complexity", "space_complexity", "better_algorithm", "feedback")
_LIST_FIELDS = ("strengths", "weaknesses")


def normalize_review_result(result: dict) -> dict:
    """LLM 응답을 저장 가능한 형태로 정규화한다(생산자 한 곳에서 끝낸다).

    `.get(key, default)` 는 키가 있고 값이 None 이면 default 를 적용하지 않는다 —
    그 None 이 NOT NULL 컬럼으로 흘러가 IntegrityError 가 된다.

    리스트 필드는 실패 양상이 다르다. `json.dumps(None)` 은 문자열 `"null"` 을 만들어
    NOT NULL 을 조용히 통과하고, 읽을 때 None 이 되어 API 가 null 을 내보낸다.
    """
    if result.get("efficiency") not in ("good", "ok", "poor"):
        result["efficiency"] = "ok"
    for key in _STRING_FIELDS:
        result[key] = result.get(key) or ""
    for key in _LIST_FIELDS:
        value = result.get(key)
        result[key] = value if isinstance(value, list) else []
    return result


def _shorten_statement(statement: str) -> str:
    """본문을 상한까지 자르고 잘렸다고 적는다. 상한이 예제에 걸리면 그 예제 앞에서 자른다 —
    값이 잘린 예제를 모델이 온전한 입출력으로 읽지 않게."""
    if len(statement) <= _MAX_STATEMENT_CHARACTERS:
        return statement
    # 머리가 상한을 걸쳐도 시작이 상한 안이면 잡는다.
    cut = statement.rfind(_SAMPLE_HEAD, 0, _MAX_STATEMENT_CHARACTERS + len(_SAMPLE_HEAD))
    if cut == -1:
        cut = _MAX_STATEMENT_CHARACTERS
    return statement[:cut] + "\n…(본문이 길어 이하 생략)"


def build_review_prompts(
    problem_information: dict, problem_statement: str, code: str, language: str = ""
) -> tuple[str, str]:
    """(system, user) 프롬프트. SQL 언어면 쿼리 리뷰 판을, 아니면 알고리즘 판을 쓴다 — JSON 키는 같다."""
    tags_text = ", ".join(problem_information["tags"]) if problem_information["tags"] else "태그 없음"
    platform = (problem_information.get("platform") or "boj").lower()
    if platform not in PLATFORM_LABELS:
        raise build_unsupported_platform_error(platform)
    platform_label = PLATFORM_LABELS[platform]
    problem_label = problem_information.get("problem_reference") or problem_information.get("id")
    sql = is_sql_language(language)
    kind = "SQL 문제와 쿼리" if sql else "문제와 풀이 코드"

    user_prompt = f"""다음 {platform_label} {kind}를 분석해주세요.

## 문제 정보
- 플랫폼: {platform_label}
- 문제 식별자: {problem_label}
- 제목: {problem_information["title"]}
- 난이도: {problem_information["tier_name"]} (티어 {problem_information["tier"]})
- 알고리즘 태그: {tags_text}
- 제출 언어: {language or "미상"}

## 문제 설명
{_shorten_statement(problem_statement)}

## 제출 코드
```{_get_fence_hint(language)}
{code}
```

{_INSTRUCTIONS_SQL if sql else _INSTRUCTIONS_ALGORITHM}"""
    return (_SYSTEM_PROMPT_SQL if sql else _SYSTEM_PROMPT_ALGORITHM), user_prompt


def analyze_code(problem_information: dict, problem_statement: str, code: str, language: str = "") -> dict:
    system_prompt, user_prompt = build_review_prompts(problem_information, problem_statement, code, language)

    claude_raw = ask_claude(system_prompt, user_prompt)
    if claude_raw is not None:
        try:
            parsed = parse_review_json(claude_raw)
        except ValueError:
            parsed = None
        # Claude 경로는 JSON 모드 없이 부르므로 `[]`·`null` 같은 객체 아닌 JSON 도 올 수 있다.
        if isinstance(parsed, dict):
            return normalize_review_result(parsed)
        logger.warning("Claude 리뷰 응답을 JSON 객체로 읽지 못함 — OpenAI 호환 엔드포인트로 넘어간다")

    client = get_client()
    response = client.chat.completions.create(
        model=GPT_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        response_format={"type": "json_object"},
        max_tokens=_MAX_TOKENS_REVIEW,
    )

    require_choice(response)
    if response.choices[0].finish_reason == "length":
        # max_tokens 에 걸려 JSON 이 중간에 잘렸다. 사람이 읽을 수 있는 에러로 분기한다.
        raise ValueError(f"AI 응답이 최대 토큰({_MAX_TOKENS_REVIEW})을 초과해 잘렸습니다. 코드가 너무 길 수 있습니다.")

    raw = get_choice_text(response)
    if not raw:
        raise ValueError("AI 가 빈 응답을 돌려줬습니다. 잠시 후 다시 시도해주세요.")
    return normalize_review_result(parse_review_json(raw))


def get_cumulative_analysis(tag_statistics: list[dict], review_history: list[dict], weaknesses: list[dict]) -> str:
    # 빈 입력 안내는 라우터(routes/report.py)가 400 으로 낸다.

    prompt = _build_cumulative_prompt(tag_statistics, review_history, weaknesses)
    claude_text = ask_claude("", prompt)
    if claude_text is not None:
        return claude_text
    return _ask_cumulative_report(prompt)


def _build_weakness_text(weaknesses: list[dict]) -> str:
    """유형마다 문제 수와 최근 지적 _REPORT_EXAMPLES_PER_TYPE 개. weaknesses 는 group_weaknesses 의 결과다."""
    lines = []
    for group in weaknesses:
        lines.append(f"- {group['label']}: 문제 {group['problem_count']}개")
        lines += [
            f"  - {item['title']}: {item['text'][:_REPORT_EXAMPLE_CHARACTERS]}"
            for item in group["items"][:_REPORT_EXAMPLES_PER_TYPE]
        ]
    return "\n".join(lines) or "(없음)"


def _build_cumulative_prompt(tag_statistics: list[dict], review_history: list[dict], weaknesses: list[dict]) -> str:
    """태그 통계 상위 20개, 최근 풀이 10개, 유형별로 묶은 개선할 점으로 누적 분석 프롬프트를 만든다."""
    statistics_text = "\n".join(
        f"- {statistic['tag']}: 총 {statistic['total_count']}회 "
        f"(잘함 {statistic['good_count']}회, 부족 {statistic['poor_count']}회)"
        for statistic in tag_statistics[:20]
    )

    recent_problems = "\n".join(
        # tier_name 을 쓴다. CF 행은 tier 가 항상 0 이다.
        # tier_name 은 BOJ 가 "Gold V", CF 가 "Codeforces 1400" 으로 양쪽 다 의미를 갖는다.
        f"- [{review['tier_name'] or '난이도 미상'}] {review['title']} ({', '.join(review['tags'][:3])})"
        f" → {review['efficiency']}"
        for review in review_history[:10]
    )

    prompt = f"""다음은 알고리즘 문제 풀이 누적 데이터입니다. 모든 분석은 반드시 한국어로 작성하세요.

## 태그별 통계
{statistics_text}

## 최근 풀이 기록
{recent_problems}

## 리뷰에서 받은 개선할 점 (유형별)
{_build_weakness_text(weaknesses)}

이 데이터를 분석하여:
1. 강점 알고리즘 영역 (2-3가지)
2. 취약 알고리즘 영역 (2-3가지)
3. 되풀이되는 지적과 고치는 방법 (2-3가지)
4. 학습 우선순위 추천
5. 전반적인 성장 방향

을 300자 이상으로 설명해주세요."""
    return prompt


def _ask_cumulative_report(prompt: str) -> str:
    """OpenAI 호환 엔드포인트에 누적 분석을 묻는다. 잘리거나 비면 ValueError."""
    client = get_client()
    response = client.chat.completions.create(
        model=GPT_MODEL,
        messages=[{"role": "user", "content": prompt}],
        max_tokens=_MAX_TOKENS_REPORT,
    )

    # 인덱싱보다 먼저 확인한다. 순서가 바뀌면 빈 응답에서 IndexError 가 난다.
    require_choice(response)
    if response.choices[0].finish_reason == "length":
        # max_tokens 에 걸려 리포트가 중간에서 잘렸다. 사람이 읽을 수 있는 에러로 분기한다.
        raise ValueError(
            f"AI 응답이 최대 토큰({_MAX_TOKENS_REPORT})을 초과해 잘렸습니다. 데이터가 너무 많을 수 있습니다."
        )

    text = get_choice_text(response)
    if not text.strip():
        # 빈 문자열을 그대로 반환하면 프론트가 오류 안내 없이 빈 카드를 그린다.
        raise ValueError("AI 가 빈 응답을 돌려줬습니다. 잠시 후 다시 시도해주세요.")
    return text
