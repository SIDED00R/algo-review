"""문제 질문 답변과 단계별 힌트 — 뷰어가 보낸 문제 본문·질문(앞선 대화 포함)으로 답을 만든다."""

from config import settings
from definitions.platforms import PLATFORM_LABELS
from llm.claude_gate import ask_claude
from llm.llm_client import GPT_MODEL, get_choice_text, get_client, require_choice

_MAX_TOKENS = settings.openai_max_tokens or 2048

_SYSTEM_PROMPT = """당신은 경쟁 프로그래밍 튜터입니다. 사용자가 아래 문제를 풀다가 질문합니다.
질문 범위에 맞춰 답하세요 — 힌트를 물으면 힌트만, 풀이나 코드를 물으면 풀이나 코드를 줍니다.
사용자 코드가 함께 오면 질문과 관련해서만 코드를 봅니다. 들여쓰기 문자(탭, 공백)는 앱의 에디터가
바꿀 수 있으니 지적하지 않습니다.
모든 답은 한국어 마크다운으로 쓰고, 수식은 $...$ 로 감쌉니다."""

# 단계별 힌트 — (이름, 그 단계에서 알려 줄 범위). 뒤로 갈수록 풀이에 가깝다.
HINT_STEPS = (
    ("접근 방향", "문제를 어떤 눈으로 봐야 하는지만 짚어 주세요. 알고리즘과 자료구조의 이름은 말하지 않습니다."),
    ("핵심 아이디어", "쓸 알고리즘이나 자료구조와 그것이 맞는 이유를 알려 주세요. 풀이 순서는 말하지 않습니다."),
    ("풀이 순서", "입력부터 출력까지의 풀이 순서와 시간 복잡도를 단계로 알려 주세요. 코드는 쓰지 않습니다."),
)
_HINT_SYSTEM_PROMPT = """당신은 경쟁 프로그래밍 튜터입니다. 스스로 풀려는 사용자에게 한 단계씩 힌트를 줍니다.
이번 단계에서 허락된 범위만 알려 주고, 그보다 더 나아간 내용은 절대 쓰지 마세요.
한국어 마크다운으로 다섯 문장 안팎으로 쓰고, 수식은 $...$ 로 감쌉니다. 인사말과 머리말은 쓰지 않습니다."""


def _build_user_prompt(
    platform: str,
    problem_reference: str,
    title: str,
    statement: str,
    question: str,
    code: str = "",
    history: list[dict] | None = None,
) -> str:
    """문제와 질문을 한 프롬프트로 묶는다.

    history 는 앞선 [{"question", "answer"}] 이다. 서버는 대화를 저장하지 않는다.
    """
    parts = [
        "## 문제",
        f"- 플랫폼: {PLATFORM_LABELS[platform]}",
        f"- 문제 식별자: {problem_reference}",
        f"- 제목: {title or '미상'}",
        "",
        statement.strip() or "(본문 없음 — 제목과 식별자로만 판단하세요)",
    ]
    if code.strip():
        parts += ["", "## 사용자 코드", "```", code, "```"]
    for turn in history or []:
        parts += ["", "## 앞선 질문", turn["question"], "", "## 앞선 답변", turn["answer"]]
    parts += ["", "## 이번 질문", question]
    return "\n".join(parts)


def answer_question(
    platform: str,
    problem_reference: str,
    title: str,
    statement: str,
    question: str,
    code: str = "",
    history: list[dict] | None = None,
) -> tuple[str, str]:
    """질문에 답하고 (답, 답한 모델 표시 이름)을 준다. 모델 이름은 뷰어가 답 옆에 적는다.

    빈 답은 사람이 읽을 수 있는 ValueError 로 알린다.
    """
    user_prompt = _build_user_prompt(platform, problem_reference, title, statement, question, code, history)
    return _ask_tutor(_SYSTEM_PROMPT, user_prompt)


def write_hint(
    platform: str, problem_reference: str, title: str, statement: str, step: int, received_hints: list[str]
) -> str:
    """step(1부터) 단계의 힌트. received_hints 는 앞 단계에서 준 힌트다."""
    name, scope = HINT_STEPS[step - 1]
    history = [
        {"question": f"{index}단계 힌트를 주세요.", "answer": hint}
        for index, hint in enumerate(received_hints, start=1)
    ]
    question = f"{step}단계 힌트({name})를 주세요. {scope}"
    user_prompt = _build_user_prompt(platform, problem_reference, title, statement, question, history=history)
    return _ask_tutor(_HINT_SYSTEM_PROMPT, user_prompt)[0]


def _ask_tutor(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    """LLM 에 물어 (답, 답한 모델 표시 이름)을 준다."""
    claude_text = ask_claude(system_prompt, user_prompt)
    if claude_text is not None:
        return claude_text, "Claude"

    response = get_client().chat.completions.create(
        model=GPT_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=_MAX_TOKENS,
    )
    require_choice(response)
    text = get_choice_text(response)
    if not text:
        raise ValueError("AI 가 빈 응답을 돌려줬습니다. 잠시 후 다시 시도해주세요.")
    if response.choices[0].finish_reason == "length":
        text += "\n\n_(⚠️ 답이 길어 뒷부분이 잘렸습니다.)_"
    return text, GPT_MODEL
