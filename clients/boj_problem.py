"""백준 문제 페이지 수집 — 뷰어 응답, 리뷰용 본문, README 섹션을 만든다."""

import copy
import logging
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup, ParserRejectedMarkup

from clients.errors import ProblemNotFoundError
from clients.http_headers import BROWSER_USER_AGENT

logger = logging.getLogger("uvicorn.error")

_BOJ_BASE = "https://www.acmicpc.net"

_HEADERS = {
    "User-Agent": BROWSER_USER_AGENT,
    "Accept-Language": "ko-KR,ko;q=0.9,en-US;q=0.8,en;q=0.7",
}

# 뷰어 섹션 키 → 페이지 요소 id. statement·input·output 은 CF 뷰어의 statement_sections_ko 와 같은 키다.
_SECTION_IDS = {
    "statement": "problem_description",
    "input": "problem_input",
    "output": "problem_output",
    "limit": "problem_limit",
    "hint": "problem_hint",
}

_BLOCK_TAGS = ["p", "div", "li", "tr", "pre", "table", "ul", "ol", "blockquote", "h1", "h2", "h3", "h4", "h5", "h6"]
# 줄 정리 동안 `<pre>` 자리를 지키는 표식. 본문에 나올 수 없는 글자다.
_PREFORMATTED_PLACEHOLDER = "\x00"


def build_boj_problem_url(problem_id: int | str) -> str:
    """문제 페이지 URL 을 만든다."""
    return f"{_BOJ_BASE}/problem/{problem_id}"


def _fetch_boj_soup(problem_id: int) -> BeautifulSoup:
    """문제 페이지를 받아 파싱한다. 없는 문제는 ProblemNotFoundError, 그 밖의 실패는 예외 전파."""
    response = requests.get(build_boj_problem_url(problem_id), headers=_HEADERS, timeout=10)
    if response.status_code == 404:
        raise ProblemNotFoundError(f"백준에 없는 문제입니다: {problem_id}")
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")


def _absolutize_links(element) -> None:
    """상대 경로 그림·링크를 절대 URL 로 바꾼다 — 앱 도메인에서 그리면 상대 경로가 앱을 가리킨다."""
    for node in element.select("img[src]"):
        node["src"] = urljoin(_BOJ_BASE + "/", node["src"])
    for node in element.select("a[href]"):
        node["href"] = urljoin(_BOJ_BASE + "/", node["href"])


def _get_section_html(soup: BeautifulSoup, element_id: str) -> str:
    element = soup.find(id=element_id)
    if element is None:
        return ""
    _absolutize_links(element)
    html = element.decode_contents().strip()
    # 빈 섹션도 요소는 있다(`<div id="problem_hint">\n</div>`) — 글자도 그림도 없으면 비었다고 본다.
    return html if (element.get_text(strip=True) or element.find("img")) else ""


def _format_script(operator: str, text: str) -> str:
    if not text:
        return ""  # 빈 첨자(`<sub> </sub>`)가 없는 `^`·`_` 를 만들지 않게
    return f"{operator}{text}" if len(text) <= 1 else f"{operator}{{{text}}}"


def _get_section_text(soup: BeautifulSoup, element_id: str) -> str:
    """섹션의 텍스트판. 요소가 없으면 빈 문자열."""
    element = soup.find(id=element_id)
    return "" if element is None else _convert_element_to_text(copy.copy(element))  # 화면용 HTML 은 원본에서 뽑는다


def convert_section_html_to_text(html: str) -> str:
    """섹션 HTML 의 텍스트판. 번역한 본문을 sections_text 와 같은 모양으로 바꾼다."""
    return _convert_element_to_text(BeautifulSoup(html, "html.parser"))


def _convert_element_to_text(element) -> str:
    """요소를 텍스트로 바꾼다(요소를 고쳐 쓴다). 첨자는 `2^{31}`·`F_{n-1}` 로 접는다.

    줄은 블록 요소·`<br>`·원문 개행에서 나누고, 줄마다 앞뒤 공백을 지우고 빈 줄은 버린다.
    `<pre>` 안은 원문 그대로 둔다 — 의사 코드·격자는 들여쓰기가 뜻을 가진다.
    """
    # 안쪽 첨자부터 접는다 — 바깥을 먼저 바꾸면 안쪽 노드가 트리에서 떨어져 replace_with 가 실패한다.
    for node in reversed(element.find_all(["sup", "sub"])):
        node.replace_with(_format_script("^" if node.name == "sup" else "_", node.get_text(strip=True)))
    for node in element.find_all("br"):
        node.replace_with("\n")
    preformatted = []
    for node in element.find_all("pre"):
        # 백준 `<pre>` 는 여는 태그 뒤 개행으로 시작한다 — 그대로 두면 블록마다 빈 줄이 생긴다.
        preformatted.append(node.get_text().replace("\r\n", "\n").lstrip("\n").rstrip())
        node.replace_with(f"\n{_PREFORMATTED_PLACEHOLDER}\n")
    for node in element.find_all(_BLOCK_TAGS):
        node.append("\n")
    lines = (line.strip() for line in element.get_text().splitlines())
    blocks = iter(preformatted)
    return "\n".join(next(blocks) if line == _PREFORMATTED_PLACEHOLDER else line for line in lines if line)


def _extract_limits(soup: BeautifulSoup) -> tuple[str, str]:
    """시간 제한과 메모리 제한을 읽는다. 열 순서가 아니라 머리글 글자로 찾는다."""
    table = soup.find(id="problem-info")
    if table is None:
        return "", ""
    headers = [header_cell.get_text(strip=True) for header_cell in table.select("thead th")]
    cells = [data_cell.get_text(" ", strip=True) for data_cell in table.select("tbody td")]
    by_header = dict(zip(headers, cells, strict=False))
    return by_header.get("시간 제한", ""), by_header.get("메모리 제한", "")


def _is_special_judge(soup: BeautifulSoup) -> bool:
    """`스페셜 저지` 표시. 정답으로 인정하는 출력이 여럿이라(답이 여러 개, 실수 오차 허용 등) 예제 출력과 달라도 맞을 수 있다."""
    return soup.select_one(".problem-label-spj") is not None


def _extract_samples(soup: BeautifulSoup) -> list[dict]:
    """예제 입출력 쌍. 번호로 짝짓는다 — 출력 없는 예제(인터랙티브 등)는 빈 출력으로 둔다.

    앞 공백은 남긴다(격자·그림 입력에서 의미가 있다). 끝 공백·개행만 지운다."""
    samples = []
    number = 1
    while True:
        input_block = soup.find(id=f"sample-input-{number}")
        if input_block is None:
            return samples
        output_block = soup.find(id=f"sample-output-{number}")
        samples.append(
            {
                "input": input_block.get_text().replace("\r\n", "\n").rstrip(),
                "output": output_block.get_text().replace("\r\n", "\n").rstrip() if output_block is not None else "",
            }
        )
        number += 1


def scrape_boj_problem(problem_id: int) -> dict:
    """뷰어 응답의 원재료. 없는 문제는 ProblemNotFoundError, 요청 실패는 예외 전파.

    본문은 받은 언어 그대로다. sections_html 은 정화하지 않은 HTML 이라 화면이 정화해서 그린다.
    sections_text 는 질문 칸 문맥과 GitHub README 본문이 쓰는 텍스트판이다.
    """
    soup = _fetch_boj_soup(problem_id)
    title_element = soup.find(id="problem_title")
    time_limit, memory_limit = _extract_limits(soup)
    sections_text = {key: _get_section_text(soup, element_id) for key, element_id in _SECTION_IDS.items()}
    sections_html = {key: _get_section_html(soup, element_id) for key, element_id in _SECTION_IDS.items()}
    if not any(sections_text.values()) and not any(sections_html.values()):
        # 200 인데 본문 요소가 하나도 없다 — 페이지 구조가 바뀌었다. 빈 뷰어를 캐시하지 않게 실패로 올린다.
        raise RuntimeError(f"백준 문제 페이지에서 본문을 찾지 못했습니다: {problem_id}")
    return {
        "problem_id": problem_id,
        "title": title_element.get_text(strip=True) if title_element else f"문제 {problem_id}",
        "time_limit": time_limit,
        "memory_limit": memory_limit,
        "sections_html": sections_html,
        "sections_text": sections_text,
        "samples": _extract_samples(soup),
        "url": build_boj_problem_url(problem_id),
    }


def _read_boj_sections(soup: BeautifulSoup) -> dict:
    """BOJ 문제 페이지의 세 섹션 텍스트판(뷰어와 같다 — 첨자는 `2^{31}` 로 접힌다). 페이지에 없는 섹션은 값이 None 이다."""

    def _get_text(element_id):
        return _get_section_text(soup, element_id) if soup.find(id=element_id) else None

    return {
        "description": _get_text("problem_description"),
        "input": _get_text("problem_input"),
        "output": _get_text("problem_output"),
    }


def get_boj_problem_statement(problem_id: int) -> str:
    """LLM 리뷰용 본문. 예제를 붙이고, 스페셜 저지면 맨 앞에 알린다 — 본문은 길면 뒤가 잘린다."""
    try:
        soup = _fetch_boj_soup(problem_id)
    except (requests.RequestException, ProblemNotFoundError, ParserRejectedMarkup) as e:
        logger.warning("BOJ 문제 본문 수집 실패 (problem_id=%s): %s", problem_id, e)
        return f"크롤링 실패: {e}"

    sections = _read_boj_sections(soup)
    parts = []
    if sections["description"] is not None:
        parts.append("【문제】\n" + sections["description"])
    if sections["input"] is not None:
        parts.append("【입력】\n" + sections["input"])
    if sections["output"] is not None:
        parts.append("【출력】\n" + sections["output"])
    if not parts:
        return "문제 설명을 가져올 수 없습니다."

    if _is_special_judge(soup):
        parts.insert(
            0,
            "【채점】\n스페셜 저지 문제다. 정답으로 인정하는 출력이 여럿일 수 있어"
            "(답이 여러 개, 실수 오차 허용 등) 예제 출력과 달라도 맞을 수 있다.",
        )
    for number, sample in enumerate(_extract_samples(soup), start=1):
        parts.append(f"【예제 입력 {number}】\n{sample['input']}")
        if sample["output"]:
            parts.append(f"【예제 출력 {number}】\n{sample['output']}")
    return "\n\n".join(parts)


def get_boj_problem_sections(problem_id: int) -> dict | None:
    """README 용 세 섹션을 준다. 실패하면 None 이다(get_codeforces_problem_sections 와 같은 계약).

    200 응답인데 세 섹션이 모두 없는 경우(페이지 구조 변경)도 실패로 본다.
    """
    try:
        sections = _read_boj_sections(_fetch_boj_soup(problem_id))
    except (requests.RequestException, ProblemNotFoundError, ParserRejectedMarkup) as e:
        logger.warning("BOJ 문제 섹션 수집 실패 (problem_id=%s): %s", problem_id, e)
        return None
    if not any(sections.values()):
        logger.warning("BOJ 문제 섹션이 비어 있음 — 페이지 구조 변경 가능 (problem_id=%s)", problem_id)
        return None
    return {
        "description": sections["description"] or "",
        "input": sections["input"] or "",
        "output": sections["output"] or "",
    }
