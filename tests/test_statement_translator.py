"""문제 본문 번역 — 수식 이미지 마커는 번호로 바꿔 보내고 번역문에서 원래 URL 로 되돌린다.
외국어 본문 판정은 수식·코드·변수 이름을 글로 치지 않는다."""

from types import SimpleNamespace

import pytest

from llm import claude_client, statement_translator

_URL_A = "https://espresso.codeforces.com/a7487d7e62f90136b78ae3fbf0a008396f146e13.png"
_URL_B = "https://espresso.codeforces.com/488158367221f441ba94b9475c03436069df2a7e.png"

# 수식 안에 꾸밈 태그가 있어도(`$ <b>k</b>$`) 수식 하나로 묶여야 뒤따르는 `$` 짝이 밀리지 않는다.
_LATEX_HTML = (
    "<p>There are $N$ <code>#</code> cells and $ <b>k</b>$. Each $1 \\le N$.</p>"
    '<pre>a $x$ b</pre><p><img src="a.png"/> Print $N$.</p>'
)


def test_translate_statement_reordered_markers_restore_their_own_urls(monkeypatch):
    # 번역문은 어순이 바뀌어 마커 순서도 바뀐다. 번호마다 제 URL 로 돌아가야 다른 수식 이미지가 끼지 않는다.
    monkeypatch.setattr(claude_client.settings, "claude_code_oauth_token", "tok")
    monkeypatch.setattr(claude_client, "complete", lambda system, user: "상대는 ⟦img:1⟧ 이고 확률은 ⟦img:0⟧ 이다")

    translated = statement_translator.translate_statement(
        f"probability is ⟦img:{_URL_A}⟧ and the rival is ⟦img:{_URL_B}⟧", "t", source="Codeforces"
    )

    assert translated == (
        "상대는 ⟦img:https://espresso.codeforces.com/488158367221f441ba94b9475c03436069df2a7e.png⟧ 이고 "
        "확률은 ⟦img:https://espresso.codeforces.com/a7487d7e62f90136b78ae3fbf0a008396f146e13.png⟧ 이다"
    )


@pytest.mark.parametrize(
    ("sections_html", "is_foreign"),
    [
        # 한국어 문제의 제한 섹션에는 한글이 없다(1016) — 섹션만 보면 외국어로 잘못 판정한다.
        (["<p>제곱ㄴㄴ수가 몇 개 있는지 세어보자.</p>", "<ul><li>1 ≤ min ≤ 1,000</li><li>min ≤ max</li></ul>"], False),
        # 수식과 코드에 영문이 길어도 글은 한국어다.
        (["<p>$\\operatorname{lowerbound}(value)$ 를 구하라.</p><pre>int main() { return zero; }</pre>"], False),
        (["<p>Output the number of <code>#</code> cells, where $1 \\le N \\le 10^5$.</p>", ""], True),
        (["<p>Профессор любит разгадывать загадки.</p>"], True),
        (["<p>整数 $N$ が与えられます。</p>"], True),
        # 글이 없는 본문(그림이나 수식뿐)은 번역할 것이 없다.
        (['<p><img src="a.png"/> $a_1 + \\cdots + a_n$, 1 ≤ N ≤ 100</p>'], False),
    ],
)
def test_is_foreign_statement_math_code_and_variables_present_judges_by_prose(sections_html, is_foreign):
    assert statement_translator.is_foreign_statement(sections_html) is is_foreign


def _translate_latex_html(monkeypatch, answer: str) -> str:
    monkeypatch.setattr(claude_client.settings, "claude_code_oauth_token", "tok")
    monkeypatch.setattr(claude_client, "complete", lambda system_prompt, user_prompt: answer)
    return statement_translator.translate_statement(_LATEX_HTML, "t", source="BOJ", html=True, latex=True)


def test_translate_statement_latex_restores_formulas_images_and_code(monkeypatch):
    """`⟦0개` 처럼 닫는 괄호가 빠진 표시도 되돌린다. 되풀이되던 수식은 한 번만 남아도 된다."""
    translated = _translate_latex_html(
        monkeypatch, "<p>⟦1⟧ 칸이 ⟦0개이고 ⟦2⟧ 와 ⟦3⟧ 이다.</p>⟦4⟧<p>⟦5⟧ 출력하시오.</p>"
    )

    assert translated == (
        "<p><code>#</code> 칸이 $N$개이고 $ <b>k</b>$ 와 $1 \\le N$ 이다.</p>"
        '<pre>a $x$ b</pre><p><img src="a.png"/> 출력하시오.</p>'
    )


@pytest.mark.parametrize(
    "answer",
    [
        "<p>⟦1⟧ 칸이 ⟦0⟧개이고 ⟦2⟧ 이다.</p>⟦4⟧<p>⟦5⟧</p>",  # ⟦3⟧ 이 사라졌다
        "<p>⟦1⟧ 칸이 ⟦0⟧개이고 ⟦2⟧ 와 ⟦3⟧ 이다.</p>⟦4⟧<p>⟦5⟧ ⟦9⟧</p>",  # 없는 번호
        "<p>⟦1⟧ 칸이 ⟦0개⟧이고 ⟦2⟧ 와 ⟦3⟧ 이다.</p>⟦4⟧<p>⟦5⟧</p>",  # 표시 안에 글이 들어갔다
    ],
)
def test_translate_statement_latex_lost_formula_raises(monkeypatch, answer):
    """수식이 빠진 번역은 틀린 문제가 된다 — 라우터가 원문을 보여 주게 실패로 올린다."""
    with pytest.raises(ValueError):
        _translate_latex_html(monkeypatch, answer)


def test_translate_statement_empty_answer_raises(monkeypatch):
    """빈 응답을 원문으로 바꿔 돌려주면 라우터가 번역된 것으로 보고 원문을 오래 저장한다."""
    choice = SimpleNamespace(message=SimpleNamespace(content=None, refusal=None), finish_reason="stop")
    completions = SimpleNamespace(create=lambda **kwargs: SimpleNamespace(choices=[choice]))
    monkeypatch.setattr(claude_client, "is_configured", lambda: False)
    monkeypatch.setattr(
        statement_translator, "get_client", lambda: SimpleNamespace(chat=SimpleNamespace(completions=completions))
    )

    with pytest.raises(ValueError):
        statement_translator.translate_statement("Print it.", "t", source="Codeforces")
