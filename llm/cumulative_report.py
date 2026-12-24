"""누적 리포트 — 태그 통계, 최근 풀이, 되풀이된 지적을 묶어 LLM 에 학습 방향을 묻는다."""

from config import settings
from llm.claude_gate import ask_claude
from llm.llm_client import GPT_MODEL, get_choice_text, get_client, require_choice

_MAX_TOKENS = settings.openai_report_max_tokens
# 리포트에 싣는 개선할 점 — 유형마다 최근 것 몇 개를, 문장마다 이만큼만.
_EXAMPLES_PER_TYPE = 3
_EXAMPLE_CHARACTERS = 200


def get_cumulative_analysis(tag_statistics: list[dict], review_history: list[dict], weaknesses: list[dict]) -> str:
    """누적 기록으로 학습 방향을 분석한 글을 준다. 답이 잘리거나 비면 ValueError."""
    # 빈 입력 안내는 라우터(routes/report.py)가 400 으로 낸다.

    prompt = _build_cumulative_prompt(tag_statistics, review_history, weaknesses)
    claude_text = ask_claude("", prompt)
    if claude_text is not None:
        return claude_text
    return _ask_cumulative_report(prompt)


def _build_weakness_text(weaknesses: list[dict]) -> str:
    """유형마다 문제 수와 최근 지적 _EXAMPLES_PER_TYPE 개. weaknesses 는 group_weaknesses 의 결과다."""
    lines = []
    for group in weaknesses:
        lines.append(f"- {group['label']}: 문제 {group['problem_count']}개")
        lines += [
            f"  - {item['title']}: {item['text'][:_EXAMPLE_CHARACTERS]}" for item in group["items"][:_EXAMPLES_PER_TYPE]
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
        max_tokens=_MAX_TOKENS,
    )

    require_choice(response)
    if response.choices[0].finish_reason == "length":
        # max_tokens 에 걸려 리포트가 중간에서 잘렸다. 사람이 읽을 수 있는 에러로 분기한다.
        raise ValueError(f"AI 응답이 최대 토큰({_MAX_TOKENS})을 초과해 잘렸습니다. 데이터가 너무 많을 수 있습니다.")

    text = get_choice_text(response)
    if not text.strip():
        # 빈 문자열을 그대로 반환하면 프론트가 오류 안내 없이 빈 카드를 그린다.
        raise ValueError("AI 가 빈 응답을 돌려줬습니다. 잠시 후 다시 시도해주세요.")
    return text
