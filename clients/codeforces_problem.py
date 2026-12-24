"""Codeforces 문제 메타와 페이지 수집 — 제목·제한·본문·예제를 긁고 수식을 화면(KaTeX)과 README 가 쓰는 모양으로 바꾼다."""

import logging
import re
from itertools import zip_longest
from urllib.parse import urljoin, urlsplit

import requests
from bs4 import BeautifulSoup
from lxml import etree

from clients.codeforces import (
    CODEFORCES_HEADERS,
    build_codeforces_problem_url,
    find_problemset_problem,
    normalize_codeforces_problem_reference,
)
from clients.errors import ProblemNotFoundError, UpstreamUnavailableError
from definitions.difficulty_levels import get_codeforces_rating_label

logger = logging.getLogger("uvicorn.error")

# 본문을 볼 수 없는 gym 문제가 문제 페이지 대신 이동하는 주소의 마지막 부분(실측)과 그 이유.
_HIDDEN_REASON_BY_PATH_END = {
    "attachments": "본문이 PDF 로만 있어 여기서 볼 수 없습니다",
    "enter": "로그인해야 볼 수 있습니다",
}

# CF 문제 페이지 본문 컨테이너 xpath — 섹션(div[2~4])과 예제(div[5]) 추출이 공용
_CODEFORCES_PROBLEM_BASE_XPATH = '//*[@id="pageContent"]/div[3]/div[2]/div'

# 수식 이미지 마커의 파이썬 쪽 정의다. static/js/problem-modal.js 의 restoreFormulaImages 가 같은 정규식을
# 따로 가지므로 함께 바꾼다.
TEX_IMAGE_MARKER = re.compile(r"⟦img:(https?://[^⟧\s]+)⟧")

# KaTeX 0.16 이 유니코드로 인식하지 못하는 기호만 LaTeX 명령으로 바꾼다.
_KATEX_UNSUPPORTED = {
    "×": r"\times",
    "÷": r"\div",
    "±": r"\pm",
    "°": r"^\circ",
    "″": r"\prime\prime",
    "¬": r"\lnot",
}


class _StatementHiddenError(ProblemNotFoundError):
    """문제는 있지만 본문을 앱에서 볼 수 없다."""


def get_codeforces_problem_statement(problem_reference: str) -> str:
    """LLM 리뷰용 본문을 준다. 수집에 실패하면 예외 대신 안내 문자열을 돌려준다."""
    contest_id, index = normalize_codeforces_problem_reference(problem_reference)
    urls = [
        f"https://codeforces.com/problemset/problem/{contest_id}/{index}",
        build_codeforces_problem_url(problem_reference),
    ]

    for attempt, url in enumerate(urls, start=1):
        try:
            response = requests.get(url, headers=CODEFORCES_HEADERS, timeout=15)
            response.raise_for_status()
            soup = BeautifulSoup(response.text, "html.parser")
            statement = soup.select_one(".problem-statement")
            if statement:
                return statement.get_text(separator="\n", strip=True)
        except Exception as e:  # noqa: BLE001 재시도 루프
            logger.warning("CF 문제 본문 수집 실패 (%s, 시도 %d/%d): %s", problem_reference, attempt, len(urls), e)
            continue

    logger.error("CF 문제 본문 수집 최종 실패 (%s): 주소 %d개에서 모두 본문을 얻지 못함", problem_reference, len(urls))
    return "문제 설명 자동 수집에 실패했습니다. 제목, 난이도, 태그 기준으로 제한적으로 분석합니다."


def _normalize_codeforces_math(text: str) -> str:
    """CF 의 수식 구분자($$$…$$$ / $$$$$$…$$$$$$)를 프론트(KaTeX)가 쓰는 $…$ / $$…$$ 로 바꾼다.

    번역 실패 시 원문이 그대로 프론트로 나가므로 번역 단계가 아니라 스크래핑 단계에서 통일한다.
    디스플레이(6달러)를 먼저 처리해야 인라인 규칙이 앞의 3달러만 먹고 짝을 어긋내지 않는다.
    """
    text = re.sub(r"\$\$\$\$\$\$(.+?)\$\$\$\$\$\$", r"$$\1$$", text, flags=re.DOTALL)
    return re.sub(r"\$\$\$(.+?)\$\$\$", r"$\1$", text, flags=re.DOTALL)


def convert_tex_markers_to_markdown(text: str) -> str:
    """수식 이미지 마커를 마크다운 이미지로 바꾼다 — GitHub README push 경로용."""
    return TEX_IMAGE_MARKER.sub(r"![수식](\1)", text)


def _drop_element_keeping_tail(element, replacement: str = "") -> None:
    """element 를 트리에서 빼되 뒤따르는 텍스트(tail)는 살린다.

    lxml 의 remove() 는 element.tail 까지 함께 버리기 때문에, 그냥 지우면
    "<script>…</script>본문" 의 "본문" 같은 뒤 텍스트가 조용히 사라진다.
    """
    parent = element.getparent()
    if parent is None:
        return
    text = replacement + (element.tail or "")
    previous = element.getprevious()
    if previous is not None:
        previous.tail = (previous.tail or "") + text
    else:
        parent.text = (parent.text or "") + text
    parent.remove(element)


def _convert_to_katex_math(text: str) -> str:
    for symbol, command in _KATEX_UNSUPPORTED.items():
        text = text.replace(symbol, command)
    return text


def _replace_tex_spans_with_latex(element) -> None:
    """구형 문제의 <span class="tex-span"> 수식을 $…$ LaTeX 로 바꾼다.

    구형 문제는 $$$ 대신 이 마크업을 쓰는데, itertext() 로 평탄화하면
    "10<sup> - 6</sup>" 이 "10  - 6" 즉 "10 빼기 6" 으로 읽혀 의미가 뒤바뀐다.
    첨자를 ^{}/_{} 로 옮기고 전체를 $…$ 로 감싸 KaTeX 가 렌더하게 한다.
    """
    for span in element.xpath('.//span[contains(@class,"tex-span")]'):
        # 첨자를 안쪽부터 텍스트로 접는다. 바깥부터 접으면 안쪽 첨자 표시가 사라진다.
        for node in reversed(span.xpath(".//sup | .//sub")):
            inner = " ".join("".join(node.itertext()).split())
            operator = "^" if node.tag == "sup" else "_"
            _drop_element_keeping_tail(node, f"{operator}{{{inner}}}" if inner else "")
        # split() 은 CF 가 즐겨 쓰는 얇은 공백(U+2009)까지 일반 공백으로 정규화한다.
        body = " ".join("".join(span.itertext()).split())
        if not body:
            _drop_element_keeping_tail(span)
        elif "$" in body:
            _drop_element_keeping_tail(span, body)  # 짝이 어긋나므로 감싸지 않는다
        else:
            _drop_element_keeping_tail(span, f"${_convert_to_katex_math(body)}$")


def _replace_tex_images_with_markers(element) -> None:
    """수식 이미지 <img class="tex-formula"> 를 ⟦img:URL⟧ 마커 텍스트로 치환한다.

    구형 문제의 수식은 alt 없는 PNG 라 itertext() 평탄화에서 통째로 사라진다.
    프론트가 이 마커를 <img> 로 되살린다.
    """
    for image in element.xpath('.//img[contains(@class,"tex-formula")]'):
        source = image.get("src", "")
        if source:
            # 소비처 정규식이 https?:// 만 매칭한다 — 프로토콜 상대 경로를 절대 URL 로 승격한다.
            if not re.match(r"^https?://", source):
                source = urljoin("https://codeforces.com", source)
            _drop_element_keeping_tail(image, f"⟦img:{source}⟧")


def _extract_codeforces_xpath_text(tree: etree._Element, expression: str) -> str:
    """선택한 요소의 텍스트를 뽑는다.

    조회 전용이 아니라 tree 를 in-place 로 변경한다 — 선택된 서브트리에서
    script/style/section-title 과 수식 <img> 를 실제로 제거한다. 같은 tree 를 다른
    xpath 로 다시 읽으면 이미 제거된 상태를 본다.
    """
    nodes = tree.xpath(expression)
    if not nodes:
        return ""
    element = nodes[0]
    # script/noscript/style 은 MathJax 마크업이라 itertext() 에서 수식이 중복된다.
    # section-title 은 "Input"/"Output" 제목이 본문에 섞이는 것을 막으려고 제거한다.
    for unwanted in element.xpath(
        './/*[self::script or self::noscript or self::style or contains(@class,"section-title")]'
    ):
        _drop_element_keeping_tail(unwanted)
    _replace_tex_spans_with_latex(element)
    _replace_tex_images_with_markers(element)
    return _normalize_codeforces_math(" ".join(element.itertext()).strip())


def _extract_samples(container) -> list[dict]:
    """예제 입출력 쌍 목록.

    CF는 sample-test 가 문제당 하나이고 그 안에 input/output <pre> 쌍이 여러 개 들어간다.
    인터랙티브 문제처럼 output 이 없는 쪽은 빈 문자열로 둔다.
    """
    samples = []
    for test in container.xpath('.//div[contains(@class,"sample-test")]'):
        input_blocks = test.xpath('.//div[contains(@class,"input")]//pre')
        output_blocks = test.xpath('.//div[contains(@class,"output")]//pre')
        for input_block, output_block in zip_longest(input_blocks, output_blocks):
            samples.append(
                {
                    "input": "\n".join(input_block.itertext()).strip() if input_block is not None else "",
                    "output": "\n".join(output_block.itertext()).strip() if output_block is not None else "",
                }
            )
    return samples


def _extract_codeforces_sections(tree) -> dict:
    return {
        "description": _extract_codeforces_xpath_text(tree, f"{_CODEFORCES_PROBLEM_BASE_XPATH}/div[2]"),
        "input": _extract_codeforces_xpath_text(tree, f"{_CODEFORCES_PROBLEM_BASE_XPATH}/div[3]"),
        "output": _extract_codeforces_xpath_text(tree, f"{_CODEFORCES_PROBLEM_BASE_XPATH}/div[4]"),
    }


def _fetch_codeforces_tree(problem_reference: str):
    """CF 문제 페이지 → (lxml 트리, url, contest_id, index).

    호출마다 새 트리를 만든다 — _extract_codeforces_xpath_text 가 트리를 in-place 로 바꾸므로 공유할 수 없다.

    Raises:
        ValueError: 문제 번호 형식이 다르다.
        ProblemNotFoundError: 없는 문제다. 있지만 본문을 볼 수 없으면 _StatementHiddenError 다.
        requests.RequestException: 요청이 실패했다.
    """
    contest_id, index = normalize_codeforces_problem_reference(problem_reference)
    url = build_codeforces_problem_url(problem_reference)
    response = requests.get(url, headers=CODEFORCES_HEADERS, timeout=15)
    path = urlsplit(response.url).path
    # CF 는 없는 문제에 404 가 아니라 첫 화면으로 가는 302 를 준다(실측).
    if path == "/":
        raise ProblemNotFoundError(f"Codeforces 에 없는 문제입니다: {contest_id}{index}")
    hidden_reason = _HIDDEN_REASON_BY_PATH_END.get(path.rsplit("/", 1)[-1])
    if hidden_reason:
        raise _StatementHiddenError(
            f"Codeforces 문제 {contest_id}{index} 는 {hidden_reason}. 원래 사이트에서 열어 주세요."
        )
    response.raise_for_status()
    return etree.fromstring(response.content, etree.HTMLParser()), url, contest_id, index


def _read_problem_page(problem_reference: str) -> dict:
    """문제 페이지에서 제목, 난이도, 태그를 공식 API 의 문제 항목과 같은 키로 읽는다. 볼 수 없는 문제는 빈 dict 다."""
    try:
        tree, _url, _contest_id, index = _fetch_codeforces_tree(problem_reference)
    except _StatementHiddenError:
        return {}
    title = _extract_codeforces_xpath_text(tree, '//*[contains(@class,"problem-statement")]//div[@class="title"]')
    if not title:
        # 점검 화면처럼 문제가 없는 200 페이지다. 넘기면 자리표시 제목과 빈 태그가 리뷰 기록에 남는다.
        raise UpstreamUnavailableError("Codeforces 문제 페이지를 해석할 수 없습니다.")
    labels = [" ".join(node.itertext()).strip() for node in tree.xpath('//*[contains(@class,"tag-box")]')]
    return {
        "name": title.removeprefix(f"{index}. "),
        "rating": next((int(label[1:]) for label in labels if re.fullmatch(r"\*\d+", label)), None),
        "tags": [label for label in labels if not label.startswith("*")],
    }


def get_codeforces_problem_information(problem_reference: str) -> dict:
    """문제 메타를 준다. 문제집 목록에 없는 문제는 문제 페이지에서 읽는다.

    Raises:
        ValueError: 문제 번호 형식이 다르거나 공식 API 가 요청을 거절했다.
        ProblemNotFoundError: 없는 문제다.
        UpstreamUnavailableError: 문제집 목록을 받지 못했거나 문제 페이지를 해석하지 못했다.
        requests.RequestException: 문제 페이지 요청이 실패했다.
    """
    contest_id, index = normalize_codeforces_problem_reference(problem_reference)
    problem = find_problemset_problem(contest_id, index) or _read_problem_page(problem_reference)
    return {
        "id": 0,
        "platform": "codeforces",
        "problem_reference": f"{contest_id}{index}",
        "title": problem.get("name") or f"Problem {contest_id}{index}",
        "tier": 0,
        "tier_name": get_codeforces_rating_label(problem.get("rating")),
        "tags": problem.get("tags", []),
        "url": build_codeforces_problem_url(problem_reference),
    }


def get_codeforces_problem_sections(problem_reference: str) -> dict | None:
    """README 용 본문, 입력, 출력 섹션을 준다.

    실패하면 None 이다 — 호출부가 빈 섹션으로 착각해 기존 README 본문을 지우지 않도록 구분한다.
    """
    try:
        tree, _url, _contest_id, _index = _fetch_codeforces_tree(problem_reference)
        sections = _extract_codeforces_sections(tree)
    except (ValueError, requests.RequestException, ProblemNotFoundError, AttributeError, etree.LxmlError) as e:
        logger.warning("CF 문제 섹션 수집 실패 (%s): %s", problem_reference, e)
        return None
    if not any(sections.values()):
        logger.warning("CF 문제 섹션이 비어 있음 — 점검 화면이나 페이지 구조 변경 가능 (%s)", problem_reference)
        return None
    return sections


def scrape_codeforces_problem(problem_reference: str) -> dict:
    """CF 문제 페이지에서 제목/제한/본문/예제/노트를 raw(미번역)로 추출.

    Raises:
        ValueError: 문제 번호 형식이 다르다.
        ProblemNotFoundError: 없는 문제이거나 본문을 볼 수 없다.
        requests.RequestException: 요청이 실패했다.
    """
    tree, url, contest_id, index = _fetch_codeforces_tree(problem_reference)

    def _extract_limit_value(expression: str) -> str:
        nodes = tree.xpath(expression)
        if not nodes:
            return ""
        element = nodes[0]
        property_nodes = element.xpath('.//*[contains(@class,"property-title")]')
        property_text = " ".join(property_nodes[0].itertext()).strip() if property_nodes else ""
        full_text = " ".join(element.itertext()).strip()
        return full_text.replace(property_text, "", 1).strip()

    note_text = _extract_codeforces_xpath_text(tree, '//*[contains(@class,"note")]')

    sample_container = tree.xpath(f"{_CODEFORCES_PROBLEM_BASE_XPATH}/div[5]")
    samples = _extract_samples(sample_container[0]) if sample_container else []

    sections = _extract_codeforces_sections(tree)

    return {
        "title": _extract_codeforces_xpath_text(tree, '//div[@class="title"]') or f"CF {problem_reference}",
        "time_limit": _extract_limit_value('//div[contains(@class,"time-limit")]'),
        "memory_limit": _extract_limit_value('//div[contains(@class,"memory-limit")]'),
        "statement": sections["description"],
        "input": sections["input"],
        "output": sections["output"],
        "note": note_text,
        "samples": samples,
        "url": url,
        "contest_id": str(contest_id),
        "index": index,
    }
