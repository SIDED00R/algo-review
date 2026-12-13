"""CF 문제 페이지 추출: 수식 구분자 정규화, 구형 수식 마크업, 수식 이미지 마커, 섹션과 예제."""

from lxml import etree

from clients import codeforces
from clients.codeforces import extract_codeforces_xpath_text, normalize_codeforces_math


def _parse(html: str):
    # 실제 CF 페이지는 <meta charset> 이 있어 인코딩이 자동 감지되지만,
    # 조각 HTML 에는 없으므로 여기서 명시해야 한글이 깨지지 않는다.
    return etree.fromstring(html.encode(), etree.HTMLParser(encoding="utf-8"))


def test_normalize_codeforces_math_display_and_inline_return_katex_delimiters():
    text = "합은 $$$$$$x + y$$$$$$ 이고 $$$x$$$ 는 정수다"

    assert normalize_codeforces_math(text) == "합은 $$x + y$$ 이고 $x$ 는 정수다"


def test_normalize_codeforces_math_adjacent_inline_math_stays_separate():
    assert normalize_codeforces_math("$$$a$$$ and $$$b$$$") == "$a$ and $b$"


def test_extract_codeforces_xpath_text_codeforces_math_returns_katex_delimiters():
    tree = _parse('<div id="d"><p>put $$$n$$$ dishes, $$$t_i$$$ minutes</p></div>')

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == "put $n$ dishes, $t_i$ minutes"


def test_extract_codeforces_xpath_text_tex_image_returns_marker_and_keeps_following_text():
    """수식 이미지는 alt 가 없어 텍스트로 평탄화하면 사라진다. 프론트가 마커를 <img> 로 되살린다."""
    tree = _parse(
        '<div id="d"><p>probability is '
        '<img class="tex-formula" src="https://espresso.codeforces.com/a7487d.png"/>'
        " for SmallR</p></div>"
    )

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == (
        "probability is ⟦img:https://espresso.codeforces.com/a7487d.png⟧ for SmallR"
    )


def test_extract_codeforces_xpath_text_tex_image_without_source_returns_no_marker():
    tree = _parse('<div id="d"><p>a <img class="tex-formula"/> b</p></div>')

    assert "⟦img:" not in extract_codeforces_xpath_text(tree, '//div[@id="d"]')


def test_extract_codeforces_xpath_text_images_after_element_sibling_keep_order():
    """img 앞에 엘리먼트 형제가 있으면 마커가 parent.text 가 아니라 형제의 tail 로 붙는다."""
    tree = _parse(
        '<div id="d"><p>앞 <b>굵게</b>'
        '<img class="tex-formula" src="https://espresso.codeforces.com/1.png"/>사이'
        '<img class="tex-formula" src="https://espresso.codeforces.com/2.png"/>뒤'
        "</p></div>"
    )

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == (
        "앞  굵게 ⟦img:https://espresso.codeforces.com/1.png⟧사이⟦img:https://espresso.codeforces.com/2.png⟧뒤"
    )


def test_extract_codeforces_xpath_text_missing_element_returns_empty():
    tree = _parse("<div><p>nothing</p></div>")

    assert extract_codeforces_xpath_text(tree, '//div[@id="missing"]') == ""


def test_extract_codeforces_xpath_text_section_title_and_script_return_body_only():
    """프론트가 '노트' 라벨을 따로 붙이고, script 는 MathJax 마크업이라 수식이 중복된다."""
    tree = _parse(
        '<div class="note"><div class="section-title">Note</div><script>var mathjax = 1;</script>본문이다</div>'
    )

    assert extract_codeforces_xpath_text(tree, '//div[contains(@class,"note")]') == "본문이다"


def test_extract_codeforces_xpath_text_tex_span_superscript_returns_latex_superscript():
    # 구형 문제의 범위 표기: 마커를 잃으면 "10  - 6" 처럼 읽혀 의미가 뒤바뀐다.
    tree = _parse('<div id="d"><span class="tex-span">10<sup class="upper-index"> - 6</sup></span></div>')

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == "$10^{- 6}$"


def test_extract_codeforces_xpath_text_tex_span_subscript_returns_latex_subscript():
    tree = _parse('<div id="d"><span class="tex-span"><i>t</i><sub class="lower-index">i</sub></span></div>')

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == "$t_{i}$"


def test_extract_codeforces_xpath_text_tex_span_thin_space_returns_plain_space():
    # CF 는 수식 안에 얇은 공백(U+2009)을 즐겨 쓴다 — 일반 공백으로 정규화돼야 한다.
    tree = _parse('<div id="d"><span class="tex-span">1 ≤ <i>w</i> ≤ 100</span></div>')
    text = extract_codeforces_xpath_text(tree, '//div[@id="d"]')
    assert text == "$1 ≤ w ≤ 100$"
    assert " " not in text


def test_extract_codeforces_xpath_text_tex_span_katex_unsupported_symbol_returns_command():
    # KaTeX 0.16 은 × 를 유니코드로 인식하지 못한다 (≤ 는 인식하므로 그대로 둔다).
    tree = _parse('<div id="d"><span class="tex-span"><i>n</i> × <i>m</i></span></div>')

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == "$n \\times m$"


def test_extract_codeforces_xpath_text_tex_span_with_dollar_returns_unwrapped():
    # 이미 $ 가 있으면 감싸면 짝이 어긋난다.
    tree = _parse('<div id="d"><span class="tex-span">$k$</span></div>')

    assert extract_codeforces_xpath_text(tree, '//div[@id="d"]') == "$k$"


def _build_problem_page(samples_html: str) -> bytes:
    """`problem-statement` 의 자식이 header, 본문, 입력, 출력, 예제 묶음(`sample-tests`) 순인 CF 문제 페이지."""
    return (
        '<html><body><div id="pageContent"><div></div><div></div>'
        '<div><div></div><div><div class="problem-statement">'
        '<div class="header"><div class="title">A. Watermelon</div>'
        '<div class="time-limit"><div class="property-title">time limit</div>1 second</div>'
        '<div class="memory-limit"><div class="property-title">memory limit</div>256 MB</div></div>'
        "<div>Pete and Billy bought a watermelon of weight $$$w$$$.</div>"
        '<div><div class="section-title">Input</div>The first line contains $$$w$$$.</div>'
        '<div><div class="section-title">Output</div>Print YES or NO.</div>'
        f'<div class="sample-tests">{samples_html}</div>'
        "</div></div></div></div></body></html>"
    ).encode()


class _PageResponse:
    def __init__(self, content: bytes):
        self.content = content

    def raise_for_status(self):
        return None


def test_scrape_codeforces_problem_problem_page_returns_limits_sections_and_samples(monkeypatch):
    samples = (
        '<div class="sample-test"><div class="input"><pre>8</pre></div><div class="output"><pre>YES</pre></div></div>'
    )
    monkeypatch.setattr(codeforces.requests, "get", lambda *args, **kwargs: _PageResponse(_build_problem_page(samples)))

    assert codeforces.scrape_codeforces_problem("4A") == {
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
    monkeypatch.setattr(codeforces.requests, "get", lambda *args, **kwargs: _PageResponse(_build_problem_page(samples)))

    assert codeforces.scrape_codeforces_problem("4A")["samples"] == [
        {"input": "1", "output": "ok"},
        {"input": "2", "output": ""},
    ]
