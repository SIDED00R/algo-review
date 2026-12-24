"""외부에서 온 글을 HTML 로 그릴 때 정화나 이스케이프를 거치는지 — 마크다운, 제목, 백준 본문 섹션.

마크다운과 제목은 새 파일이 생겨도 빠지지 않게 static/js 전체의 소스 문자열을 검사한다. 정규식은 공백·인용부호·줄바꿈이
바뀌어도 거짓 빨강이 나지 않게 쓴다. 실행해서 확인할 수 있는 동작은 tests/js 에 둔다.
"""

import re
from pathlib import Path

import pytest

_JS_DIRECTORY = Path(__file__).resolve().parent.parent / "static" / "js"

# 제목을 이스케이프 없이 끼우는 곳. 그릴 때 이스케이프한다(아래 테스트가 그 자리를 고정한다).
_RAW_TITLE_INTERPOLATIONS = {
    "home.js": ["problem.title", "pickObjectParticle(problem.title)"],
}


def _extract_js_function_body(source, signature):
    """`signature` 로 시작하는 함수의 본문을 중괄호 균형으로 잘라낸다."""
    start = source.index(signature)
    # 매개변수 목록 안의 중괄호(구조 분해 기본값 `({ force = false } = {})`)를 본문으로
    # 착각하면 안 된다 — 괄호 깊이 0 에서 처음 만나는 `{` 가 본문이다.
    depth = 0
    brace = None
    for i in range(start, len(source)):
        if source[i] == "(":
            depth += 1
        elif source[i] == ")":
            depth -= 1
        elif source[i] == "{" and depth == 0:
            brace = i
            break
    assert brace is not None, f"{signature} 의 본문 시작을 찾지 못했다"
    depth = 0
    for i in range(brace, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return source[brace : i + 1]
    raise AssertionError(f"{signature} 의 닫는 괄호를 찾지 못했다")


@pytest.fixture(scope="module")
def js():
    """static/js 파일 본문을 이름으로 읽는다."""
    return {path.name: path.read_text(encoding="utf-8") for path in sorted(_JS_DIRECTORY.glob("*.js"))}


def test_render_markdown_parsed_html_is_sanitized(js):
    """리뷰·답변은 LLM 출력이다. HTML 로 그리기 전에 정화한다."""
    body = _extract_js_function_body(js["safe-html.js"], "function renderMarkdown")
    assert re.search(r"DOMPurify\s*\.\s*sanitize\(\s*getMarkdownParser\(\)\s*\.\s*parse\(", body)


@pytest.mark.parametrize("path", sorted(_JS_DIRECTORY.glob("*.js")), ids=lambda path: path.name)
def test_js_file_markdown_rendering_never_calls_marked_parse_directly(path):
    """marked 를 직접 부르면 renderMarkdown 의 정화를 건너뛴다."""
    assert "marked.parse" not in path.read_text(encoding="utf-8")


@pytest.mark.parametrize("path", sorted(_JS_DIRECTORY.glob("*.js")), ids=lambda path: path.name)
def test_js_file_problem_title_interpolation_escaped_outside_text_sinks(path):
    """문제 제목은 외부 사이트와 가져온 GitHub 저장소에서 온다. HTML 템플릿에 그대로 넣으면 제목으로 스크립트가 들어온다."""
    # escapeHtml( 로 시작하지 않으면서 title 이라는 낱말이 든 보간 전부(폴백 `|| ''`·체인 접근 포함).
    raw = re.findall(r"\$\{\s*(?!escapeHtml\()([^{}]*?\btitle\b[^{}]*?)\s*\}", path.read_text(encoding="utf-8"))
    assert raw == _RAW_TITLE_INTERPOLATIONS.get(path.name, [])


def test_today_problem_raw_title_is_escaped_in_heading(js):
    """_RAW_TITLE_INTERPOLATIONS 의 제목은 홈의 오늘 풀 문제 문장으로 간다. 그 문장을 그릴 때 이스케이프한다."""
    today = _extract_js_function_body(js["home.js"], "function showTodayProblem")
    assert re.search(r"buildTodayHtml\(\{\s*heading:\s*`[^`]*\$\{problem\.title\}", today)
    assert re.search(
        r"escapeHtml\(\s*heading\s*\)", _extract_js_function_body(js["home.js"], "function buildTodayHtml")
    )


def test_problem_header_title_is_inserted_as_text(js):
    """풀이 창 제목은 HTML 템플릿에 끼우지 않고 글자로 넣는다."""
    header = _extract_js_function_body(js["problem-modal.js"], "function renderProblemHeader")
    assert re.search(r"getElementById\(\s*['\"]pm-title['\"]\s*\)\.textContent\s*=\s*problem\.title\b", header)


def test_build_sections_html_html_sections_are_sanitized(js):
    """백준 본문 섹션은 원문 HTML 이다. 정화 없이 넣으면 본문으로 스크립트가 들어온다."""
    body = _extract_js_function_body(js["problem-modal.js"], "function buildSectionsHtml")
    assert re.search(r"sanitizeHtml\(\s*sections\[key\]\s*\)", body)
