"""프론트엔드 불변식: HTML 정화와 제목 이스케이프, 임시 저장본·GitHub 저장소를 덮어쓰는 경로.

빌드 스텝과 JS 테스트 러너가 없어 소스 문자열을 정규식으로 검사한다. 공백·인용부호·줄바꿈이 바뀌어도
거짓 빨강이 나지 않게 쓴다.
"""

import re
from pathlib import Path

import pytest

_JS_DIRECTORY = Path(__file__).resolve().parent.parent / "static" / "js"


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


def test_render_markdown_without_dompurify_escapes_text(js):
    """DOMPurify 가 로드되지 않았으면 정화 없이 그리지 않고 글자로 보여 준다."""
    body = _extract_js_function_body(js["safe-html.js"], "function renderMarkdown")
    assert re.search(r"typeof\s+DOMPurify\s*===\s*['\"]undefined['\"]", body)
    assert re.search(r"escapeHtml\(\s*raw\s*\)", body)


@pytest.mark.parametrize("path", sorted(_JS_DIRECTORY.glob("*.js")), ids=lambda path: path.name)
def test_js_file_markdown_rendering_never_calls_marked_parse_directly(path):
    """marked 를 직접 부르면 renderMarkdown 의 정화를 건너뛴다."""
    assert "marked.parse" not in path.read_text(encoding="utf-8")


# 제목을 이스케이프 없이 끼우는 곳. 그릴 때 이스케이프한다(아래 테스트가 그 자리를 고정한다).
_RAW_TITLE_INTERPOLATIONS = {
    "home.js": ["problem.title", "pickObjectParticle(problem.title)"],
}


@pytest.mark.parametrize("path", sorted(_JS_DIRECTORY.glob("*.js")), ids=lambda path: path.name)
def test_js_file_problem_title_interpolation_escaped_outside_text_sinks(path):
    """문제 제목은 외부 사이트와 가져온 GitHub 저장소에서 온다. HTML 템플릿에 그대로 넣으면 제목으로 스크립트가 들어온다."""
    # escapeHtml( 로 시작하지 않으면서 title 이라는 낱말이 든 보간 전부(폴백 `|| ''`·체인 접근 포함).
    raw = re.findall(r"\$\{\s*(?!escapeHtml\()([^{}]*?\btitle\b[^{}]*?)\s*\}", path.read_text(encoding="utf-8"))
    assert raw == _RAW_TITLE_INTERPOLATIONS.get(path.name, [])


def test_raw_title_outside_escape_call_is_inserted_as_text(js):
    """위 목록의 제목은 홈의 오늘 풀 문제 문장으로 가고, 풀이 창 제목은 보간 없이 넣는다. 둘 다 글자로 들어간다."""
    today = _extract_js_function_body(js["home.js"], "function showTodayProblem")
    assert re.search(r"buildTodayHtml\(\{\s*heading:\s*`[^`]*\$\{problem\.title\}", today)
    assert re.search(
        r"escapeHtml\(\s*heading\s*\)", _extract_js_function_body(js["home.js"], "function buildTodayHtml")
    )
    header = _extract_js_function_body(js["problem-modal.js"], "function renderProblemHeader")
    assert re.search(r"getElementById\(\s*['\"]pm-title['\"]\s*\)\.textContent\s*=\s*problem\.title\b", header)


def test_build_sections_html_html_sections_are_sanitized(js):
    """백준 본문 섹션은 원문 HTML 이다. 정화 없이 넣으면 본문으로 스크립트가 들어온다."""
    body = _extract_js_function_body(js["problem-modal.js"], "function buildSectionsHtml")
    assert re.search(r"sanitizeHtml\(\s*sections\[key\]\s*\)", body)


def test_save_draft_before_successful_load_skips_autosave(js):
    """저장본을 읽지 못한 자리에서 자동 저장하면 첫 타이핑이 그 저장본을 덮어쓴다."""
    body = _extract_js_function_body(js["draft.js"], "async function saveDraft")
    assert re.search(r"!\s*state\.loaded\s*&&\s*!\s*manual", body)


def test_bind_draft_load_failure_keeps_autosave_off(js):
    """조회가 실패하면 catch 에서 끝내고 loaded 를 세우지 않는다. 세우면 위의 자동 저장 가드가 풀린다."""
    body = _extract_js_function_body(js["draft.js"], "async function bindDraft")
    catch_body = _extract_js_function_body(body, "catch")
    assert body.index("state.loaded = true") > body.index("catch")
    assert re.search(r"\breturn\s*;?\s*\}$", catch_body), catch_body
    assert not re.search(r"state\.loaded\s*=\s*true", catch_body), catch_body


def test_bind_draft_locks_editor_and_awaits_pending_save_before_load(js):
    """조회 중에 친 글자나 아직 끝나지 않은 앞 저장이 있으면, 다음 자동 저장이 저장본을 옛 내용이나 조각으로 덮는다."""
    body = _extract_js_function_body(js["draft.js"], "async function bindDraft")
    load = body.index("fetchJsonOk(")
    assert body.index("lockEditor(editorId, true)") < body.index("await state.pendingSave") < load


def test_unbind_draft_chains_pending_saves(js):
    """앞 저장과 잇지 않으면, 다른 문제를 거쳐 금방 돌아왔을 때 옛 코드가 복원되고 자동 저장이 새 코드를 덮는다."""
    body = _extract_js_function_body(js["draft.js"], "async function unbindDraft")
    assert "state.pendingSave = Promise.all([state.pendingSave, saved])" in body


def test_save_draft_while_loading_skips_even_manual_save(js):
    """조회 중인 에디터는 비어 있다. 이때 '임시 저장' 버튼이 저장하면 서버가 저장본을 지운다."""
    body = _extract_js_function_body(js["draft.js"], "async function saveDraft")
    assert re.search(r"if\s*\([^)]*\.isReadOnly\(\)\s*\)\s*return", body)


def test_open_problem_modal_releases_previous_draft_before_reset(js):
    """뷰어를 연 채 다른 문제를 열 때다. 자리를 먼저 떼지 않으면 비운 에디터가 옛 문제의 저장본을 덮는다."""
    body = _extract_js_function_body(js["problem-modal.js"], "async function openProblemModal")
    release = body.index("unbindDraft('pm-code')")
    for reset in ("resetProblemModal(", "startViewerSolutionMode(", "setEditorValue('pm-code', '')"):
        assert release < body.index(reset), reset


def test_open_problem_modal_clears_editor_before_binding_draft(js):
    """순서가 뒤집히면 복원한 코드를 곧바로 지우고, 그 빈 값이 임시 저장본을 덮어쓴다."""
    body = _extract_js_function_body(js["problem-modal.js"], "async function openProblemModal")
    clear = re.search(r"setEditorValue\(\s*['\"]pm-code['\"]\s*,\s*['\"]['\"]\s*\)", body)
    bind = re.search(r"\bbindDraft\(\s*['\"]pm-code['\"]", body)
    assert clear and bind, "문제 뷰어가 에디터를 비우거나 임시 저장에 붙지 않는다"
    assert clear.start() < bind.start()


def test_bind_note_typing_discards_unsaved_note_of_closed_window(js):
    """저장에 실패한 채 닫힌 창의 저장 버튼이 켜져 있으면, 다음 창을 닫을 때 옛 메모가 새 메모를 덮는다."""
    body = _extract_js_function_body(js["problem-marks.js"], "function bindNote")
    listener = _extract_js_function_body(body[body.index("input.addEventListener(") :], "=>")
    discard = re.search(
        r"querySelectorAll\(\s*['\"]\[data-note-save\]['\"]\s*\)\s*\.forEach\(\s*\(?(\w+)\)?\s*=>\s*"
        r"\{\s*\1\.disabled\s*=\s*true",
        listener,
    )
    own = re.search(r"\bbutton\.disabled\s*=\s*input\.value\s*===\s*savedNote", listener)
    assert discard and own, listener
    assert discard.start() < own.start()


def test_push_github_change_check_compares_against_code_sent_for_review(js):
    """GitHub 에 올리기 전 '코드가 바뀌었다' 확인은 요청에 실은 코드·언어와 비교한다.

    응답이 온 뒤 입력칸을 다시 읽어 기준으로 삼으면 기다리는 사이 고친 코드가 확인 없이 올라가,
    README 의 리뷰와 저장소의 코드가 어긋난 채 덮어써진다.
    """
    source = js["review.js"]
    assert re.search(r"\brenderReview\(\s*result\s*,\s*data\s*,\s*payload\s*\)", source)
    assert not re.search(r"\breviewed\s*=\s*currentCodeAndLanguage\(\)", source)


def test_fill_review_form_assigns_problem_statement_unconditionally(js):
    """불러온 기록에 본문이 없어도 칸을 비운다. 이전 문제 본문이 남으면 다른 문제가 그 본문으로 리뷰된다."""
    body = _extract_js_function_body(js["load-submission.js"], "function fillReviewForm")
    assert re.search(r";\s*statement\s*\.\s*value\s*=\s*review\s*\.\s*problem_statement\s*\|\|\s*['\"]['\"]", body)
