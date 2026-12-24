"""CF 문제 페이지 추출: 수식 구분자 정규화, 구형 수식 마크업, 수식 이미지 마커, 섹션과 예제."""

from clients import codeforces_problem


def _build_problem_page(
    *, statement: str = "Pete and Billy bought a watermelon of weight $$$w$$$.", samples: str = "", note: str = ""
) -> bytes:
    """`problem-statement` 의 자식이 header, 본문, 입력, 출력, 예제 묶음, 노트 순인 CF 문제 페이지. 인자는 HTML 조각이다."""
    return (
        '<html><head><meta charset="utf-8"></head><body><div id="pageContent"><div></div><div></div>'
        '<div><div></div><div><div class="problem-statement">'
        '<div class="header"><div class="title">A. Watermelon</div>'
        '<div class="time-limit"><div class="property-title">time limit</div>1 second</div>'
        '<div class="memory-limit"><div class="property-title">memory limit</div>256 MB</div></div>'
        f"<div>{statement}</div>"
        '<div><div class="section-title">Input</div>The first line contains $$$w$$$.</div>'
        '<div><div class="section-title">Output</div>Print YES or NO.</div>'
        f'<div class="sample-tests">{samples}</div>'
        f'<div class="note">{note}</div>'
        "</div></div></div></div></body></html>"
    ).encode()


class _PageResponse:
    def __init__(self, content: bytes):
        self.content = content

    def raise_for_status(self):
        return None


def _scrape(monkeypatch, **sections: str) -> dict:
    """sections 를 넣은 페이지를 수집한다. 인자는 _build_problem_page 와 같다."""
    page = _build_problem_page(**sections)
    monkeypatch.setattr(codeforces_problem.requests, "get", lambda *args, **kwargs: _PageResponse(page))
    return codeforces_problem.scrape_codeforces_problem("4A")


def test_scrape_codeforces_problem_display_and_inline_math_returns_katex_delimiters(monkeypatch):
    problem = _scrape(monkeypatch, statement="합은 $$$$$$x + y$$$$$$ 이고 $$$x$$$ 는 정수다")

    assert problem["statement"] == "합은 $$x + y$$ 이고 $x$ 는 정수다"


def test_scrape_codeforces_problem_two_inline_formulas_returns_each_in_katex_delimiters(monkeypatch):
    problem = _scrape(monkeypatch, statement="<p>put $$$n$$$ dishes, $$$t_i$$$ minutes</p>")

    assert problem["statement"] == "put $n$ dishes, $t_i$ minutes"


def test_scrape_codeforces_problem_tex_image_returns_marker_and_keeps_following_text(monkeypatch):
    problem = _scrape(
        monkeypatch,
        statement="<p>probability is "
        '<img class="tex-formula" src="https://espresso.codeforces.com/a7487d.png"/>'
        " for SmallR</p>",
    )

    assert problem["statement"] == "probability is ⟦img:https://espresso.codeforces.com/a7487d.png⟧ for SmallR"


def test_scrape_codeforces_problem_images_after_element_sibling_keep_order(monkeypatch):
    """img 앞에 엘리먼트 형제가 있으면 마커가 parent.text 가 아니라 형제의 tail 로 붙는다."""
    problem = _scrape(
        monkeypatch,
        statement="<p>앞 <b>굵게</b>"
        '<img class="tex-formula" src="https://espresso.codeforces.com/1.png"/>사이'
        '<img class="tex-formula" src="https://espresso.codeforces.com/2.png"/>뒤</p>',
    )

    assert problem["statement"] == (
        "앞  굵게 ⟦img:https://espresso.codeforces.com/1.png⟧사이⟦img:https://espresso.codeforces.com/2.png⟧뒤"
    )


def test_scrape_codeforces_problem_note_with_section_title_and_script_returns_body_only(monkeypatch):
    """프론트가 '노트' 라벨을 따로 붙이고, script 는 MathJax 마크업이라 수식이 중복된다."""
    problem = _scrape(
        monkeypatch, note='<div class="section-title">Note</div><script>var mathjax = 1;</script>본문이다'
    )

    assert problem["note"] == "본문이다"


def test_scrape_codeforces_problem_tex_span_superscript_returns_latex_superscript(monkeypatch):
    problem = _scrape(monkeypatch, statement='<span class="tex-span">10<sup class="upper-index"> - 6</sup></span>')

    assert problem["statement"] == "$10^{- 6}$"


def test_scrape_codeforces_problem_tex_span_subscript_returns_latex_subscript(monkeypatch):
    problem = _scrape(monkeypatch, statement='<span class="tex-span"><i>t</i><sub class="lower-index">i</sub></span>')

    assert problem["statement"] == "$t_{i}$"


def test_scrape_codeforces_problem_tex_span_katex_unsupported_symbol_returns_command(monkeypatch):
    # KaTeX 0.16 은 × 를 유니코드로 인식하지 못한다 (≤ 는 인식하므로 그대로 둔다).
    problem = _scrape(monkeypatch, statement='<span class="tex-span"><i>n</i> × <i>m</i></span>')

    assert problem["statement"] == "$n \\times m$"


def test_scrape_codeforces_problem_problem_page_returns_limits_sections_and_samples(monkeypatch):
    samples = (
        '<div class="sample-test"><div class="input"><pre>8</pre></div><div class="output"><pre>YES</pre></div></div>'
    )

    assert _scrape(monkeypatch, samples=samples) == {
        "title": "A. Watermelon",
        "time_limit": "1 second",
        "memory_limit": "256 MB",
        "statement": "Pete and Billy bought a watermelon of weight $w$.",
        "input": "The first line contains $w$.",
        "output": "Print YES or NO.",
        "note": "",
        "samples": [{"input": "8", "output": "YES"}],
        "url": "https://codeforces.com/problemset/problem/4/A",
        "contest_id": "4",
        "index": "A",
    }


def test_scrape_codeforces_problem_sample_without_output_returns_empty_output(monkeypatch):
    """인터랙티브 문제는 output 이 없다. 짧은 쪽에서 자르면 예제가 날아간다."""
    samples = (
        '<div class="sample-test"><div class="input"><pre>1</pre></div><div class="input"><pre>2</pre></div>'
        '<div class="output"><pre>ok</pre></div></div>'
    )

    assert _scrape(monkeypatch, samples=samples)["samples"] == [
        {"input": "1", "output": "ok"},
        {"input": "2", "output": ""},
    ]
