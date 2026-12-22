import re
from collections.abc import Iterable

from bs4 import BeautifulSoup

from claude_gate import ask_claude
from clients.codeforces import TEX_IMAGE_MARKER_RE
from config import settings
from llm_client import get_choice_text, get_client, require_choice

_MAX_TOKENS = settings.openai_max_tokens or 2000
_TEMPERATURE = settings.openai_temperature

# 번역 입력 상한. 출력만 제한하는 _MAX_TOKENS 와 달리 **입력** 토큰 비용을 막는다.
# CF 본문 한 섹션이 이 길이를 넘는 경우는 거의 없다.
MAX_TRANSLATE_LENGTH = 20_000

# 출력 상한에 걸려 잘린 번역문 끝에 붙는 안내.
TRUNCATION_NOTICE = "_(⚠️ 문제가 너무 길어 번역이 일부 생략되었습니다.)_"

_INDEX_MARKER_RE = re.compile(r"⟦img:(\d+)⟧")

# HTML 에 적힌 LaTeX 구간. 문단 같은 블록 태그는 넘지 않는다. 글자 꾸밈 태그는 수식의 일부로 본다 —
# 빼면 `$ <code>a</code>$. 글 $G$` 에서 `$` 짝이 밀려 사이의 글이 수식으로 묶인다(29000).
_MATH_BODY = r"(?:\\.|[^$<\\]|</?(?:code|em|strong|b|i|u|span|sub|sup)\b[^>]*>)+"
_MATH_PATTERN = rf"(?<!\\)\$\${_MATH_BODY}\$\$|(?<!\\)\${_MATH_BODY}\$|\\\([^<]*?\\\)|\\\[[^<]*?\\\]"
_MATH_RE = re.compile(_MATH_PATTERN, re.DOTALL)
# 번역기에 원문 대신 `⟦N⟧` 표시로 보내는 부분.
_PROTECTED_RE = re.compile(r"<pre\b.*?</pre>|<code\b.*?</code>|<img\b[^>]*>|" + _MATH_PATTERN, re.DOTALL)
# LLM 은 `⟦0⟧개` 를 `⟦0개` 로 적기도 한다 — 닫는 괄호가 없어도 번호로 되돌린다.
_PROTECTED_MARKER_RE = re.compile(r"⟦(\d+)⟧?")
_PROTECTED_GUIDE = (
    "Each ⟦N⟧ marker in the text stands for a formula, an image or a code block listed below. "
    "Keep every marker exactly as-is where it belongs in the Korean sentence. "
    "Never write out what it stands for, and do not output this list.\n"
)

# 본문 언어를 판정할 때 글로 세는 단어.
_WORD_RE = re.compile(r"[^\W\d_]{2,}")
_HANGUL_RE = re.compile(r"[가-힣]")
# 글자 중 한글이 이 비율에 못 미치면 외국어 본문이다. 외국어 본문에 한글 이름이 몇 자 섞여도 뒤집히지 않게 0 보다 크다.
_KOREAN_LETTER_SHARE = 0.1

# 수식 규칙은 입력 형식에 따라 다르다. CF 텍스트는 프런트가 KaTeX 로 그리므로 $…$ 로 감싼다.
# HTML 은 원문 표기를 그대로 둔다 — LeetCode 화면은 KaTeX 를 돌리지 않아 LaTeX 로 바꾸면
# `$1 \le n \le 10^5$` 가 그대로 보이고, 백준은 원문에 있는 `$…$` 만 KaTeX 가 그린다.
_MATH_RULE_TEXT = (
    "2. Wrap ALL mathematical expressions, variables, and constraints in LaTeX delimiters: "
    "   use $...$ for inline math (e.g., $n$, $1 \\le n \\le 10^5$, $x_i$) "
    "   and $$...$$ for display math (block equations only). "
    "   CRITICAL: Each $...$ must open and close on the SAME LINE — never put a newline inside $...$. "
)
_MATH_RULE_HTML = (
    "2. Do NOT convert anything to LaTeX and do NOT add $ delimiters. Keep mathematical "
    "   expressions, variables and constraints exactly as they appear in the HTML "
    "   (<code>, <sup>, <sub>, plain text). "
)

# HTML 조각을 번역할 때만 붙는 규칙. 태그를 옮겨 적다 깨뜨리거나 표·예제 데이터를 번역하면
# 프런트가 그리는 본문이 깨진다.
_HTML_RULES = (
    "7. The input is an HTML fragment. Keep every HTML tag and attribute exactly as-is and "
    "translate only the human-readable text between tags. "
    "Do not translate or alter anything inside <pre> or <code> elements."
)


def _mask_image_markers(text: str) -> tuple[str, list[str]]:
    """수식 이미지 마커의 URL 을 짧은 번호로 바꾼다.

    마커 URL 은 40자 hex 해시라 LLM 이 옮겨 적다 한 글자만 틀려도 깨진 이미지가 된다.
    """
    urls: list[str] = []

    def _replace_with_index(match: re.Match) -> str:
        urls.append(match.group(1))
        return f"⟦img:{len(urls) - 1}⟧"

    return TEX_IMAGE_MARKER_RE.sub(_replace_with_index, text), urls


def _unmask_image_markers(text: str, urls: list[str]) -> str:
    """번호 마커를 원래 URL 로 되돌린다. 없는 번호(LLM 이 지어낸 것)는 버린다."""

    def _replace_with_url(match: re.Match) -> str:
        index = int(match.group(1))
        return f"⟦img:{urls[index]}⟧" if index < len(urls) else ""

    return _INDEX_MARKER_RE.sub(_replace_with_url, text)


def _mask_protected_parts(html: str) -> tuple[str, list[str]]:
    """수식, 그림, 코드를 `⟦N⟧` 으로 바꾼다. 같은 내용은 같은 번호다.

    그대로 보내면 LLM 이 `$N$개` 를 `$N개` 로 옮겨 적어 그 뒤의 수식이 모두 깨진다."""
    originals: list[str] = []

    def _replace_with_marker(match: re.Match) -> str:
        if match.group() not in originals:
            originals.append(match.group())
        return f"⟦{originals.index(match.group())}⟧"

    return _PROTECTED_RE.sub(_replace_with_marker, html), originals


def _unmask_protected_parts(html: str, originals: list[str]) -> str:
    """`⟦N⟧` 을 원문으로 되돌린다. 하나라도 사라졌거나, 없는 번호가 있거나, 표시가 깨졌으면 ValueError."""
    indexes = {int(number) for number in _PROTECTED_MARKER_RE.findall(html)}
    # 번역기가 표시 대신 원문을 그대로 적었으면 사라진 것이 아니다.
    missing_count = sum(index not in indexes and original not in html for index, original in enumerate(originals))
    has_unknown_index = any(index >= len(originals) for index in indexes)
    if missing_count or has_unknown_index or re.search("[⟦⟧]", _PROTECTED_MARKER_RE.sub("", html)):
        raise ValueError(f"번역문에서 수식이나 그림이 깨졌다(사라진 것 {missing_count}개)")
    return _PROTECTED_MARKER_RE.sub(lambda match: originals[int(match.group(1))], html)


def _count_letters(html: str) -> tuple[int, int]:
    """(한글 글자 수, 그 밖의 글자 수). 수식, 코드, 첨자, 숫자, 한 글자짜리 변수 이름은 글로 치지 않는다."""
    soup = BeautifulSoup(_MATH_RE.sub(" ", html), "html.parser")
    for node in soup.find_all(["pre", "code", "sup", "sub"]):
        node.replace_with(" ")
    letters = "".join(_WORD_RE.findall(soup.get_text()))
    hangul_count = len(_HANGUL_RE.findall(letters))
    return hangul_count, len(letters) - hangul_count


def is_foreign_statement(sections_html: Iterable[str]) -> bool:
    """문제 본문이 한국어가 아닌 언어로 쓰였는지. 섹션이 아니라 문제 전체로 판정한다 —
    한국어 문제의 `min ≤ max` 같은 제한 섹션에는 한글이 한 글자도 없다."""
    counts = [_count_letters(html) for html in sections_html]
    hangul_count = sum(hangul for hangul, _ in counts)
    other_count = sum(other for _, other in counts)
    return other_count > 0 and hangul_count < _KOREAN_LETTER_SHARE * (hangul_count + other_count)


def has_prose(html: str) -> bool:
    """번역할 글이 있는지. 수식이나 숫자, 코드뿐이면 False 다."""
    return any(_count_letters(html))


def _build_system_prompt(source: str, html: bool) -> str:
    rules = (
        "You are a competitive programming translator. "
        f"Translate the given text segment from a {source} problem into natural Korean. "
        "IMPORTANT RULES: "
        "1. Always return the full translated text. Never return empty output. "
        + (_MATH_RULE_HTML if html else _MATH_RULE_TEXT)
        + "3. Do NOT add any section headers or labels (e.g., do not write '문제:', '입력:', '출력:'). "
        "4. Translate all prose naturally to Korean, whatever language it is written in. "
        "5. If the text is already in Korean or has nothing to translate, return it as-is. "
        "6. Keep every ⟦img:N⟧ marker (N is a digit) exactly as-is, in place — "
        "   it is a formula image placeholder. Do not translate, renumber, or drop it, "
        "   and never wrap it in $...$."
    )
    return rules + (" " + _HTML_RULES if html else "")


def translate_statement(text: str, title: str, *, source: str, html: bool = False, latex: bool = False) -> str:
    """번역문을 돌려준다. 응답이 비어 있으면 ValueError 를 던지고, API 예외는 전파한다.

    source 는 프롬프트에 적는 출처("Codeforces" 등). html=True 면 태그를 보존하는 규칙을 더한다.
    latex=True 는 화면이 KaTeX 로 그리는 HTML(백준)이다. 수식과 그림을 원문대로 되돌리고, 하나라도 사라졌으면
    ValueError 를 던진다. LeetCode 에는 쓰지 않는다 — 본문의 `$5 … $10` 이 금액이라 그 사이 글이 번역되지 않는다.

    응답이 max_tokens 에 걸려 잘린 경우도 성공으로 간주해 잘린 번역문 + TRUNCATION_NOTICE 를 반환한다
    (latex=True 에서 잘린 뒤쪽에만 있던 수식이나 그림이 있으면 위의 ValueError 다).

    CF 입력은 이미 clients.codeforces.normalize_codeforces_math 를 거친 $…$ 형식이다.
    """
    text, image_urls = _mask_image_markers(text)
    if latex:
        text, originals = _mask_protected_parts(text)
        translated = _unmask_protected_parts(_request_translation(text, title, source, html, originals), originals)
    else:
        translated = _request_translation(text, title, source, html, [])
    return _unmask_image_markers(translated, image_urls)


def _request_translation(text: str, title: str, source: str, html: bool, originals: list[str]) -> str:
    """originals 는 본문의 `⟦N⟧` 이 뜻하는 원문이다. 번역기가 문맥으로 읽도록 본문 앞에 목록으로 적는다."""
    system_prompt = _build_system_prompt(source, html)
    markers = "\n".join(f"⟦{index}⟧ = {original}" for index, original in enumerate(originals))
    guide = f"{_PROTECTED_GUIDE}{markers}\n\n" if originals else ""
    user_prompt = f"Problem: {title}\n\n{guide}Translate this text:\n\n{text}"

    claude_text = ask_claude(system_prompt, user_prompt)
    if claude_text is not None:
        return claude_text

    response = get_client().chat.completions.create(
        model=settings.openai_model or "gpt-4o-mini",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        max_tokens=_MAX_TOKENS,
        temperature=_TEMPERATURE,
    )
    require_choice(response)
    answer = get_choice_text(response)
    if not answer:
        raise ValueError("번역 응답이 비어 있다")
    if response.choices[0].finish_reason == "length":
        # 응답이 max_tokens 에 걸려 문장 중간에서 잘렸다. 잘린 번역을 성공으로 간주해
        # 캐시하고, 잘렸다는 사실만 사용자에게 알린다.
        return f"{answer}\n\n{TRUNCATION_NOTICE}"
    return answer
