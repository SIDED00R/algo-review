import logging

import requests
from bs4 import BeautifulSoup, ParserRejectedMarkup

from clients.boj_problem import extract_samples, fetch_boj_soup, get_section_text, is_special_judge
from clients.errors import ProblemNotFoundError
from clients.http_headers import BROWSER_USER_AGENT
from config import settings

# TIER_NAMES 의 정본은 difficulty_levels.py 다 — 여기 두면 DB 레이어가 이 모듈을 import 하게 된다.
from difficulty_levels import TIER_NAMES

logger = logging.getLogger("uvicorn.error")

SOLVED_AC_BASE = "https://solved.ac/api/v4"

# 사용자 토큰 없는 검색(이 앱의 모든 검색)은 8항·100자까지다 — 넘으면 401 SIGN_IN_REQUIRED.
# 묶음 조회는 `id:A|id:B|…` 로 8개씩 묻는다(6자리 번호 8개여도 79자).
_IDS_PER_SEARCH = 8


def _build_headers() -> dict:
    """v4 는 모든 요청에 앱 자격증명을 요구한다. settings 는 호출 시점에 읽는다."""
    return {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "application/json",
        "x-client-id": settings.solved_ac_client_id,
        "x-client-secret": settings.solved_ac_client_secret,
    }


def _pick_title(data: dict, problem_id: int) -> str:
    """백준 제목 중 한국어 → 원제. 백준 항목에서 고르지 못하면 전체 titles 에서 같은 순서로 고른다.

    titles 에는 같은 문제에 연결된 다른 OJ(정올 등) 제목도 섞여 온다 — 2884 는 정올의 한국어 원문
    `시계` 가 백준의 한국어 번역 `알람 시계` 보다 앞에 있다."""
    titles = [title for title in data.get("titles") or [] if title.get("title")]
    for candidates in ([title for title in titles if title.get("ojId") == "boj"], titles):
        ko = next((title["title"] for title in candidates if title.get("language") == "ko"), None)
        original = next((title["title"] for title in candidates if title.get("isOriginal")), None)
        if ko or original:
            return ko or original
    return f"문제 {problem_id}"


def _get_tag_names(data: dict) -> list[str]:
    """문제의 태그 이름 목록. v4 문제 응답의 태그엔 key 만 있어 이름은 태그 목록에서 붙인다.

    목록 조회 실패는 예외 전파 — key 를 이름 대신 저장하면 같은 태그가 DB 에서
    `math`·`수학` 두 이름으로 갈라진다."""
    keys = [tag.get("key") for tag in data.get("tags", []) if tag.get("key")]
    if keys and not _TAG_NAME_BY_KEY:
        _fetch_tag_catalog()
    # 공개 태그 목록에 없는 key(숨김 태그, 캐시를 채운 뒤 새로 생긴 태그)는 key 를 그대로 쓴다.
    return [_TAG_NAME_BY_KEY.get(key, key) for key in keys]


def _build_problem_metadata(data: dict, problem_id: int) -> dict:
    tier = data.get("level", 0)
    return {
        "id": problem_id,
        "title": _pick_title(data, problem_id),
        "tier": tier,
        "tier_name": TIER_NAMES.get(tier, "Unknown"),
        "tags": _get_tag_names(data),
    }


def get_problems_bulk(problem_ids: list[int]) -> dict[int, dict]:
    """번호 → 메타. 실패한 묶음은 건너뛴다(결과에 그 번호가 빠진다).

    v4 엔 묶음 조회가 없어 검색으로 8개씩 묻는다. 검색 1회는 호출 한도 3 단위, 번호별 조회는 1 단위다."""
    result = {}
    for i in range(0, len(problem_ids), _IDS_PER_SEARCH):
        batch = problem_ids[i : i + _IDS_PER_SEARCH]
        try:
            response = requests.get(
                f"{SOLVED_AC_BASE}/problems",
                params={"q": "|".join(f"id:{problem_id}" for problem_id in batch)},
                headers=_build_headers(),
                timeout=15,
            )
            response.raise_for_status()
            # 메타 조립도 try 안에 둔다 — 태그 목록 조회 실패가 import 전체를 죽이지 않게.
            problems = [
                _build_problem_metadata(data, data["problemId"])
                for data in response.json().get("problems", [])
                if data.get("problemId")
            ]
        except Exception as e:  # noqa: BLE001 항목별 처리
            logger.warning("solved.ac 문제 묶음 조회 실패 — 이 묶음은 건너뛴다: %s", e)
            continue

        for problem in problems:
            result[problem["id"]] = problem
    return result


def get_problem_information(problem_id: int) -> dict:
    """없는 문제는 404 HTTPError, 다른 OJ(정올 등)에만 있는 번호는 ProblemNotFoundError, 그 밖의 실패도 예외 전파.

    v4 는 다른 OJ 문제(번호 100022~)도 200 으로 돌려준다 — 걸러내지 않으면 그 문제의 메타가 백준 문제로 저장된다."""
    response = requests.get(f"{SOLVED_AC_BASE}/problems/{problem_id}", headers=_build_headers(), timeout=10)
    response.raise_for_status()
    data = response.json()
    if not any(judge.get("ojId") == "boj" for judge in data.get("judgeIds") or []):
        raise ProblemNotFoundError(f"백준에 없는 문제입니다: {problem_id}")
    return _build_problem_metadata(data, problem_id)


def _read_boj_sections(soup: BeautifulSoup) -> dict:
    """BOJ 문제 페이지의 세 섹션 텍스트판(뷰어와 같다 — 첨자는 `2^{31}` 로 접힌다). 페이지에 없는 섹션은 값이 None 이다."""

    def _get_text(element_id):
        return get_section_text(soup, element_id) if soup.find(id=element_id) else None

    return {
        "description": _get_text("problem_description"),
        "input": _get_text("problem_input"),
        "output": _get_text("problem_output"),
    }


def get_problem_statement(problem_id: int) -> str:
    """LLM 리뷰용 본문. 예제를 붙이고, 스페셜 저지면 맨 앞에 알린다 — 본문은 길면 뒤가 잘린다."""
    try:
        soup = fetch_boj_soup(problem_id)
    except (requests.RequestException, ProblemNotFoundError, ParserRejectedMarkup) as e:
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

    if is_special_judge(soup):
        parts.insert(
            0,
            "【채점】\n스페셜 저지 문제다. 정답으로 인정하는 출력이 여럿일 수 있어"
            "(답이 여러 개, 실수 오차 허용 등) 예제 출력과 달라도 맞을 수 있다.",
        )
    for number, sample in enumerate(extract_samples(soup), start=1):
        parts.append(f"【예제 입력 {number}】\n{sample['input']}")
        if sample["output"]:
            parts.append(f"【예제 출력 {number}】\n{sample['output']}")
    return "\n\n".join(parts)


def get_boj_problem_sections(problem_id: int) -> dict | None:
    """실패 시 None — get_codeforces_problem_sections 와 같은 계약이다.

    호출부(push_review_bundle)가 "수집 실패" 와 "본문이 비어 있음" 을 구분해야 한다.
    구분하지 못하면 본문 없는 README 로 덮어써 이미 올라간 문제 설명을 지운다.
    200 응답인데 세 섹션이 모두 없는 경우(페이지 구조 변경)도 실패로 본다."""
    try:
        sections = _read_boj_sections(fetch_boj_soup(problem_id))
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


def list_boj_problems_after(problem_id: int) -> list[dict]:
    """그 번호보다 큰 백준 문제를 번호순으로 한 쪽(최대 50개). 형식은 db.save_problems 의 것이다."""
    return _list_problems(f"oj:boj id:{problem_id + 1}..", page=1, direction="asc")


def list_recent_boj_problems(page: int) -> list[dict]:
    """번호가 큰 백준 문제부터 한 쪽(최대 50개)."""
    return _list_problems("oj:boj", page=page, direction="desc")


def _list_problems(query: str, page: int, direction: str) -> list[dict]:
    """실패는 예외로 올린다. 빈 목록은 '더 없다'는 뜻이라 실패를 빈 목록으로 바꾸면 수집이 끝난 것으로 보인다.

    `oj:boj` 를 빼면 정올처럼 다른 사이트에만 있는 문제가 섞인다."""
    response = requests.get(
        f"{SOLVED_AC_BASE}/problems",
        params={"q": query, "page": page, "sort": "id", "direction": direction},
        headers=_build_headers(),
        timeout=15,
    )
    response.raise_for_status()
    return [
        {
            "problem_reference": str(item["problemId"]),
            "problem_id": item["problemId"],
            "title": _pick_title(item, item["problemId"]),
            "level": item.get("level") or 0,
            "tags": _get_tag_names(item),
            "tag_keys": [tag["key"] for tag in item.get("tags") or [] if tag.get("key")],
            "solved_count": item.get("solvedUserCount") or 0,
        }
        for item in response.json()["problems"]
    ]


# key → 표시 이름(한국어, 없으면 영어). 태그 목록(`/tags`) 조회로 채운다.
_TAG_NAME_BY_KEY: dict[str, str] = {}


def _fetch_tag_catalog() -> None:
    """`/tags` 로 key→이름 캐시를 채운다. 실패는 예외 전파.

    목록을 다 읽은 뒤 한 번에 반영한다 — 한 항목씩 채우면 채우는 도중 다른 스레드의 `_get_tag_names` 가
    비지 않은 캐시를 보고 조회를 건너뛰어, 아직 안 들어간 태그를 key 로 돌려준다."""
    response = requests.get(f"{SOLVED_AC_BASE}/tags", headers=_build_headers(), timeout=10)
    response.raise_for_status()
    name_by_key: dict[str, str] = {}
    for item in response.json().get("tags", []):
        # `"key": null`·빈 key 항목은 건너뛴다 — 담으면 None·빈 키가 캐시에 들어간다.
        key = item.get("key") or ""
        if not key:
            continue
        names = item.get("names") or {}
        name_by_key[key] = names.get("ko") or names.get("en") or key
    _TAG_NAME_BY_KEY.update(name_by_key)


def clear_tag_names() -> None:
    """key→이름 캐시를 비운다. 다음 조회가 `/tags` 를 다시 받는다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
    _TAG_NAME_BY_KEY.clear()
