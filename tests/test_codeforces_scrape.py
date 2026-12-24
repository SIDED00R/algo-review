"""CF 문제 페이지 추출: 수식 구분자 정규화, 구형 수식 마크업, 수식 이미지 마커, 예제, 메타, 볼 수 없는 문제."""

import pytest
import requests

from clients import codeforces_problem
from clients.errors import ProblemNotFoundError, UpstreamUnavailableError


def _build_problem_page(
    *,
    statement: str = "Pete and Billy bought a watermelon of weight $$$w$$$.",
    samples: str = "",
    tags: str = "",
) -> bytes:
    """`problem-statement` 의 자식이 header, 본문, 입력, 출력, 예제 묶음 순인 CF 문제 페이지. 인자는 HTML 조각이다."""
    return (
        '<html><head><meta charset="utf-8"></head><body><div id="pageContent"><div></div><div></div>'
        '<div><div></div><div><div class="problem-statement">'
        '<div class="header"><div class="title">A. Watermelon</div></div>'
        f"<div>{statement}</div>"
        "<div></div><div></div>"
        f'<div class="sample-tests">{samples}</div>'
        f"</div></div></div></div>{tags}</body></html>"
    ).encode()


class _PageResponse:
    def __init__(self, content: bytes, url: str = "https://codeforces.com/contest/4/problem/A"):
        self.content = content
        self.text = content.decode()
        self.url = url

    def raise_for_status(self):
        return None


class _ForbiddenPageResponse(_PageResponse):
    def raise_for_status(self):
        raise requests.HTTPError("403 Client Error")


class _ProblemsetResponse:
    status_code = 200

    def json(self):
        problem = {"contestId": 1685, "index": "A", "name": "Circular Local MiniMax", "rating": 1100, "tags": []}
        return {"status": "OK", "result": {"problems": [problem], "problemStatistics": []}}


# 없는 문제의 응답.
_HOME_PAGE_RESPONSE = _PageResponse(
    b'<html><body><div class="title">Codeforces Round 1</div></body></html>', url="https://codeforces.com/"
)
# 본문이 PDF 로만 있는 문제의 응답.
_ATTACHMENTS_PAGE_RESPONSE = _PageResponse(
    b"<html><body><table><tr><td>statements.pdf</td></tr></table></body></html>",
    url="https://codeforces.com/gym/100001/attachments",
)
# 로그인해야 볼 수 있는 문제의 응답.
_LOGIN_PAGE_RESPONSE = _ForbiddenPageResponse(
    b"<html><body>Just a moment...</body></html>",
    url="https://codeforces.com/enter?back=%2Fgym%2F101001%2Fproblem%2FA",
)


def _serve_problem_page(monkeypatch, page: _PageResponse) -> None:
    """문제집 목록에는 1685A 만 있고, 문제 페이지 요청에는 page 를 준다."""
    responses = {"https://codeforces.com/api/problemset.problems": _ProblemsetResponse()}
    monkeypatch.setattr(codeforces_problem.requests, "get", lambda url, **kwargs: responses.get(url, page))


def _scrape(monkeypatch, **sections: str) -> dict:
    """sections 를 넣은 페이지를 수집한다. 인자는 _build_problem_page 와 같다."""
    page = _build_problem_page(**sections)
    monkeypatch.setattr(codeforces_problem.requests, "get", lambda *args, **kwargs: _PageResponse(page))
    return codeforces_problem.scrape_codeforces_problem("4A")


def test_scrape_codeforces_problem_display_and_inline_math_returns_katex_delimiters(monkeypatch):
    problem = _scrape(monkeypatch, statement="합은 $$$$$$x + y$$$$$$ 이고 $$$x$$$ 는 정수다")

    assert problem["statement"] == "합은 $$x + y$$ 이고 $x$ 는 정수다"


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


def test_scrape_codeforces_problem_tex_span_superscript_returns_latex_superscript(monkeypatch):
    problem = _scrape(monkeypatch, statement='<span class="tex-span">10<sup class="upper-index"> - 6</sup></span>')

    assert problem["statement"] == "$10^{- 6}$"


def test_scrape_codeforces_problem_tex_span_subscript_returns_latex_subscript(monkeypatch):
    problem = _scrape(monkeypatch, statement='<span class="tex-span"><i>t</i><sub class="lower-index">i</sub></span>')

    assert problem["statement"] == "$t_{i}$"


def test_scrape_codeforces_problem_tex_span_nested_subscript_keeps_nesting(monkeypatch):
    problem = _scrape(monkeypatch, statement='<span class="tex-span"><i>a</i><sub>l<sub>i</sub></sub></span>')

    assert problem["statement"] == "$a_{l_{i}}$"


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


def test_scrape_codeforces_problem_redirected_to_home_raises_problem_not_found(monkeypatch):
    monkeypatch.setattr(codeforces_problem.requests, "get", lambda *args, **kwargs: _HOME_PAGE_RESPONSE)

    with pytest.raises(ProblemNotFoundError):
        codeforces_problem.scrape_codeforces_problem("4Z")


@pytest.mark.parametrize("page", [_ATTACHMENTS_PAGE_RESPONSE, _LOGIN_PAGE_RESPONSE], ids=["pdf_only", "login"])
def test_scrape_codeforces_problem_hidden_statement_raises_problem_not_found(monkeypatch, page):
    monkeypatch.setattr(codeforces_problem.requests, "get", lambda *args, **kwargs: page)

    with pytest.raises(ProblemNotFoundError):
        codeforces_problem.scrape_codeforces_problem("100001A")


def test_get_codeforces_problem_information_not_in_problemset_reads_problem_page(monkeypatch):
    tags = (
        '<span class="tag-box" title="Special">*special problem</span>'
        '<span class="tag-box" title="Greedy algorithms"> greedy </span>'
        '<span class="tag-box" title="Difficulty">*1100</span>'
    )
    _serve_problem_page(
        monkeypatch, _PageResponse(_build_problem_page(tags=tags), url="https://codeforces.com/contest/1686/problem/A")
    )

    assert codeforces_problem.get_codeforces_problem_information("1686A") == {
        "id": 0,
        "platform": "codeforces",
        "problem_reference": "1686A",
        "title": "Watermelon",
        "tier": 0,
        "tier_name": "Codeforces 1100",
        "tags": ["greedy"],
        "url": "https://codeforces.com/contest/1686/problem/A",
    }


def test_get_codeforces_problem_information_page_without_problem_raises_upstream_unavailable(monkeypatch):
    page = _PageResponse(b"<html><body>maintenance</body></html>", url="https://codeforces.com/contest/1686/problem/C")
    _serve_problem_page(monkeypatch, page)

    with pytest.raises(UpstreamUnavailableError):
        codeforces_problem.get_codeforces_problem_information("1686C")


def test_get_codeforces_problem_statement_gym_only_problem_returns_statement(monkeypatch):
    """본문을 못 얻으면 AI 리뷰가 문제 설명 없이 나가고 화면에는 드러나지 않는다."""
    gym_url = "https://codeforces.com/gym/104288/problem/H"
    responses = {gym_url: _PageResponse(_build_problem_page(statement="Sort the tablets."), url=gym_url)}
    monkeypatch.setattr(
        codeforces_problem.requests, "get", lambda url, **kwargs: responses.get(url, _HOME_PAGE_RESPONSE)
    )

    assert "Sort the tablets." in codeforces_problem.get_codeforces_problem_statement("104288H")
