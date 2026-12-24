"""백준 문제 페이지 추출. 픽스처는 acmicpc.net 문제 페이지 구조를 옮긴 조각이다."""

from unittest.mock import MagicMock, patch

import pytest

from clients import boj_problem

_PAGE = """<html><body>
<div id="problem-body">
<div class="problem-text" id="problem_description">
<p>줄에 서 있는 사람의 키가 주어진다.</p>
<p>이를 식으로 써보면 F<sub>n</sub> = F<sub>n-1</sub> + F<sub>n-2</sub> 이고 $1 \\le N$ 이다.</p>
</div>
<div class="problem-text" id="problem_input">
<p>첫째 줄에 N이 주어진다. 모든 키는 2<sup>31</sup> 보다 작다. 문자 '<code>#</code>' 는 벽이다.</p>
</div>
<div class="problem-text" id="problem_output">
<p>쌍의 수를 출력한다.</p>
</div>
<div class="problem-text" id="problem_limit">
</div>
<pre class="sampledata" id="sample-input-1">  7
#.#
</pre>
<pre class="sampledata" id="sample-output-1">10
</pre>
<pre class="sampledata" id="sample-input-2">1
</pre>
</div>
</body></html>"""


def _build_response(body: str, status: int = 200) -> MagicMock:
    response = MagicMock()
    response.status_code = status
    response.text = body
    response.raise_for_status.return_value = None
    return response


def _scrape(page: str = _PAGE) -> dict:
    with patch.object(boj_problem.requests, "get", lambda *args, **kwargs: _build_response(page)):
        return boj_problem.scrape_boj_problem(3015)


def test_scrape_boj_problem_scripts_and_inline_markup_fold_into_one_line():
    text = _scrape()["sections_text"]

    assert text["input"] == "첫째 줄에 N이 주어진다. 모든 키는 2^{31} 보다 작다. 문자 '#' 는 벽이다."
    assert text["statement"] == (
        "줄에 서 있는 사람의 키가 주어진다.\n이를 식으로 써보면 F_n = F_{n-1} + F_{n-2} 이고 $1 \\le N$ 이다."
    )


def test_scrape_boj_problem_nested_scripts_fold_from_inside():
    page = _PAGE.replace("2<sup>31</sup>", "2<sup>2<sup>k</sup></sup>")

    assert (
        _scrape(page)["sections_text"]["input"]
        == "첫째 줄에 N이 주어진다. 모든 키는 2^{2^k} 보다 작다. 문자 '#' 는 벽이다."
    )


def test_scrape_boj_problem_preformatted_block_keeps_indentation():
    """의사 코드는 들여쓰기가 반복 범위를 정한다(24416). 실제 `<pre>` 처럼 CRLF 로 넣는다 —
    여는 태그 뒤 개행이 빈 줄로, `\\r` 이 줄 끝에 남지 않아야 한다."""
    page = _PAGE.replace(
        "<p>쌍의 수를 출력한다.</p>",
        "<p>쌍의 수를 출력한다.</p>\n<pre>\r\nf(n) {\r\n    return 1;\r\n}\r\n</pre>",
    )

    assert _scrape(page)["sections_text"]["output"] == "쌍의 수를 출력한다.\nf(n) {\n    return 1;\n}"


def test_scrape_boj_problem_samples_pair_by_number_and_keep_leading_spaces():
    """앞 공백은 입력의 일부다. 끝 개행만 지운다. 출력 없는 예제는 빈 출력이다."""
    assert _scrape()["samples"] == [{"input": "  7\n#.#", "output": "10"}, {"input": "1", "output": ""}]


def test_scrape_boj_problem_page_without_sections_raises():
    """본문 요소가 없는 200 페이지(구조 변경)를 빈 뷰어로 캐시하지 않는다."""
    with pytest.raises(RuntimeError):
        _scrape("<html><body><span id='problem_title'>점검 중</span></body></html>")


def _get_review_statement(page: str) -> str:
    with patch.object(boj_problem.requests, "get", lambda *args, **kwargs: _build_response(page)):
        return boj_problem.get_boj_problem_statement(3015)


def test_get_boj_problem_statement_samples_follow_sections_without_empty_output():
    """리뷰 본문 끝에 예제가 붙는다. 출력 없는 예제는 출력 칸을 빼고, 스페셜 저지가 아니면 채점 안내가 없다."""
    statement = _get_review_statement(_PAGE)

    assert statement.startswith("【문제】")
    assert statement.endswith(
        "【출력】\n쌍의 수를 출력한다.\n\n【예제 입력 1】\n  7\n#.#\n\n【예제 출력 1】\n10\n\n【예제 입력 2】\n1"
    )


def test_get_boj_problem_statement_special_judge_label_leads_statement():
    """스페셜 저지 표시가 있으면 맨 앞에 알린다."""
    label = '<span class="problem-label problem-label-spj">스페셜 저지</span>'
    statement = _get_review_statement(_PAGE.replace('<div id="problem-body">', label + '<div id="problem-body">'))

    assert statement.startswith("【채점】\n스페셜 저지 문제다.")
