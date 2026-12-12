import logging
import time
import requests

# TIER_NAMES 의 정본은 constants.py 다 — 여기 두면 DB 레이어가 이 모듈을 import 하게 된다.
from clients.boj_problem import fetch_boj_soup
from clients.utils import BROWSER_USER_AGENT, ProblemNotFound, ProblemSearchError
from config import settings
from constants import TIER_NAMES

logger = logging.getLogger("uvicorn.error")

SOLVED_AC_BASE = "https://solved.ac/api/v4"

# 사용자 토큰 없는 검색(이 앱의 모든 검색)은 8항·100자까지다 — 넘으면 401 SIGN_IN_REQUIRED.
# 묶음 조회는 `id:A|id:B|…` 로 8개씩 묻는다(6자리 번호 8개여도 79자).
_IDS_PER_SEARCH = 8


def _headers() -> dict:
    """v4 는 모든 요청에 앱 자격증명을 요구한다. settings 는 호출 시점에 읽는다."""
    return {
        "User-Agent": BROWSER_USER_AGENT,
        "Accept": "application/json",
        "x-client-id": settings.solved_ac_client_id,
        "x-client-secret": settings.solved_ac_client_secret,
    }


def _title(data: dict, problem_id: int) -> str:
    """백준 제목 중 한국어 → 원제. 백준 항목에서 고르지 못하면 전체 titles 에서 같은 순서로 고른다.

    titles 에는 같은 문제에 연결된 다른 OJ(정올 등) 제목도 섞여 온다 — 2884 는 정올의 한국어 원문
    `시계` 가 백준의 한국어 번역 `알람 시계` 보다 앞에 있다."""
    titles = [t for t in data.get("titles") or [] if t.get("title")]
    for candidates in ([t for t in titles if t.get("ojId") == "boj"], titles):
        ko = next((t["title"] for t in candidates if t.get("language") == "ko"), None)
        original = next((t["title"] for t in candidates if t.get("isOriginal")), None)
        if ko or original:
            return ko or original
    return f"문제 {problem_id}"


def _tag_names(data: dict) -> list[str]:
    """문제의 태그 이름 목록. v4 문제 응답의 태그엔 key 만 있어 이름은 태그 목록에서 붙인다.

    목록 조회 실패는 예외 전파 — key 를 이름 대신 저장하면 같은 태그가 DB 에서
    `math`·`수학` 두 이름으로 갈라진다."""
    keys = [t.get("key") for t in data.get("tags", []) if t.get("key")]
    if keys and not _TAG_NAME_BY_KEY:
        _fetch_tag_catalog()
    # 공개 태그 목록에 없는 key(숨김 태그, 캐시를 채운 뒤 새로 생긴 태그)는 key 를 그대로 쓴다.
    return [_TAG_NAME_BY_KEY.get(key, key) for key in keys]


def _problem_meta(data: dict, problem_id: int) -> dict:
    tier = data.get("level", 0)
    return {
        "id": problem_id,
        "title": _title(data, problem_id),
        "tier": tier,
        "tier_name": TIER_NAMES.get(tier, "Unknown"),
        "tags": _tag_names(data),
    }


def get_problems_bulk(problem_ids: list[int]) -> dict[int, dict]:
    """번호 → 메타. 실패한 묶음은 건너뛴다(결과에 그 번호가 빠진다).

    v4 엔 묶음 조회가 없어 검색으로 8개씩 묻는다. 검색 1회는 호출 한도 3 단위, 번호별 조회는 1 단위다."""
    result = {}
    for i in range(0, len(problem_ids), _IDS_PER_SEARCH):
        batch = problem_ids[i:i + _IDS_PER_SEARCH]
        try:
            resp = requests.get(
                f"{SOLVED_AC_BASE}/problems",
                params={"q": "|".join(f"id:{p}" for p in batch)},
                headers=_headers(),
                timeout=15,
            )
            resp.raise_for_status()
            # 메타 조립도 try 안에 둔다 — 태그 목록 조회 실패가 import 전체를 죽이지 않게.
            metas = [_problem_meta(data, data["problemId"])
                     for data in resp.json().get("problems", []) if data.get("problemId")]
        except Exception as e:
            logger.warning("solved.ac 문제 묶음 조회 실패 — 이 묶음은 건너뛴다: %s", e)
            continue

        for meta in metas:
            result[meta["id"]] = meta
    return result


def get_problem_info(problem_id: int) -> dict:
    """없는 문제는 404 HTTPError, 다른 OJ(정올 등)에만 있는 번호는 ProblemNotFound, 그 밖의 실패도 예외 전파.

    v4 는 다른 OJ 문제(번호 100022~)도 200 으로 돌려준다 — 걸러내지 않으면 그 문제의 메타가 백준 문제로 저장된다."""
    resp = requests.get(f"{SOLVED_AC_BASE}/problems/{problem_id}", headers=_headers(), timeout=10)
    resp.raise_for_status()
    data = resp.json()
    if not any(judge.get("ojId") == "boj" for judge in data.get("judgeIds") or []):
        raise ProblemNotFound(f"백준에 없는 문제입니다: {problem_id}")
    return _problem_meta(data, problem_id)


def _fetch_boj_sections(problem_id: int) -> dict:
    """BOJ 문제 페이지의 세 섹션을 담은 dict. 페이지에 없는 섹션은 값이 None 이다. 요청 실패는 예외 전파."""
    soup = fetch_boj_soup(problem_id)

    def _text(sel):
        el = soup.select_one(sel)
        return el.get_text(separator="\n", strip=True) if el else None

    return {
        "description": _text("#problem_description"),
        "input": _text("#problem_input"),
        "output": _text("#problem_output"),
    }


def get_problem_statement(problem_id: int) -> str:
    try:
        sections = _fetch_boj_sections(problem_id)

        parts = []
        if sections["description"] is not None:
            parts.append("【문제】\n" + sections["description"])
        if sections["input"] is not None:
            parts.append("【입력】\n" + sections["input"])
        if sections["output"] is not None:
            parts.append("【출력】\n" + sections["output"])

        return "\n\n".join(parts) if parts else "문제 설명을 가져올 수 없습니다."
    except Exception as e:
        return f"크롤링 실패: {e}"


def get_boj_problem_sections(problem_id: int) -> dict | None:
    """실패 시 None — get_cf_problem_sections 와 같은 계약이다.

    호출부(push_review_bundle)가 "수집 실패" 와 "본문이 비어 있음" 을 구분해야 한다.
    구분하지 못하면 본문 없는 README 로 덮어써 이미 올라간 문제 설명을 지운다.
    200 응답인데 세 섹션이 모두 없는 경우(페이지 구조 변경)도 실패로 본다."""
    try:
        sections = _fetch_boj_sections(problem_id)
    except Exception as e:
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


def search_problems_by_tag(tag_key: str, min_tier: int, max_tier: int,
                           exclude_ids: set[int], min_solved: int = 1000) -> list[dict]:
    """min_solved 명 이상이 푼 문제를 풀이 수 내림차순으로 한 페이지(최대 50개) 가져온다."""
    tier_code_by_level = _build_tier_key_map()
    # 직접 인덱싱한다 — 맵이 1~30 을 다 채우고 호출처가 그 범위로 클램프한다.
    # .get 으로 삼키면 범위 밖 tier 가 조용히 엉뚱한 검색이 된다.
    min_key = tier_code_by_level[min_tier]
    max_key = tier_code_by_level[max_tier]

    # oj:boj — v4 는 정올 등 다른 OJ 문제도 돌려준다. 백준에 없는 번호가 추천되면 링크가 깨진다.
    # 모르는 필터는 오류 없이 무시되므로 필터 이름을 바꿀 땐 /search/analyze 로 확인한다.
    query = f"tag:{tag_key} tier:{min_key}..{max_key} solved:{min_solved}.. oj:boj"
    url = f"{SOLVED_AC_BASE}/problems"
    params = {
        "q": query,
        "page": 1,
        "sort": "solved",
        "direction": "desc",
    }

    try:
        resp = requests.get(url, params=params, headers=_headers(), timeout=10)
        resp.raise_for_status()
        data = resp.json()
        items = data.get("problems", [])
    except Exception as e:
        # 전면 실패를 빈 목록으로 돌려주면 호출부가 "조건에 맞는 문제 없음"과 구분할 수 없다.
        logger.warning("solved.ac 태그 검색 실패: %s", e)
        raise ProblemSearchError("solved.ac 문제 검색에 실패했습니다.") from e

    results = []
    for item in items:
        pid = item.get("problemId")
        if pid in exclude_ids:
            continue
        tier = item.get("level", 0)
        results.append({
            "id": pid,
            "title": _title(item, pid),
            "tier": tier,
            "tier_name": TIER_NAMES.get(tier, "Unknown"),
        })

    return results


# 성공 조회로 얻은 키만 담는다(만료 없는 캐시다). 추측 키로 검색하면 200 + 빈 목록이라
# ProblemSearchError 도 나지 않고 추천이 조용히 빈다.
_TAG_KEY_CACHE: dict[str, str] = {}

# 추측 키는 만료를 달아 따로 둔다. 두 가지 실패를 구분한다:
#   - 조회 자체가 실패(장애·차단): 짧게
#   - 조회는 성공했는데 목록에 없음: 안정적인 사실이므로 길게
_FALLBACK_TTL_UNREACHABLE = 60
_FALLBACK_TTL_ABSENT = 3600
_TAG_KEY_FALLBACK: dict[str, tuple[str, float]] = {}   # key_lower -> (추측 키, 만료 시각)

# key → 표시 이름(한국어, 없으면 영어). `_TAG_KEY_CACHE` 와 같은 태그 목록 조회로 채운다.
_TAG_NAME_BY_KEY: dict[str, str] = {}


def _fetch_tag_catalog() -> None:
    """`/tags` 로 이름→key·key→이름 캐시를 채운다. 실패는 예외 전파.

    목록을 다 읽은 뒤 한 번에 반영한다 — 한 항목씩 채우면 채우는 도중 다른 스레드의 `_tag_names` 가
    비지 않은 캐시를 보고 조회를 건너뛰어, 아직 안 들어간 태그를 key 로 돌려준다."""
    resp = requests.get(f"{SOLVED_AC_BASE}/tags", headers=_headers(), timeout=10)
    resp.raise_for_status()
    key_by_name: dict[str, str] = {}
    name_by_key: dict[str, str] = {}
    for item in resp.json().get("tags", []):
        # `or ""` 로 받는다 — JSON 의 `"key": null` 은 .get 이 None 을 주고 .lower() 가
        # AttributeError 를 낸다.
        key = item.get("key") or ""
        if not key:
            continue
        names = item.get("names") or {}
        for name in names.values():
            if name:
                key_by_name[name.lower()] = key
        key_by_name[key.lower()] = key
        name_by_key[key] = names.get("ko") or names.get("en") or key
    _TAG_KEY_CACHE.update(key_by_name)
    _TAG_NAME_BY_KEY.update(name_by_key)


def _remember_guess(key_lower: str, ttl: float) -> str:
    """이름을 그대로 키로 쓰는 추측값을 만료와 함께 기록하고 돌려준다."""
    guess = key_lower.replace(" ", "_")
    _TAG_KEY_FALLBACK[key_lower] = (guess, time.time() + ttl)
    return guess


def get_tag_key_by_name(tag_name: str) -> str:
    key_lower = tag_name.lower()
    cached = _TAG_KEY_CACHE.get(key_lower)
    if cached is not None:
        return cached
    guess = _TAG_KEY_FALLBACK.get(key_lower)
    if guess is not None and time.time() < guess[1]:
        return guess[0]

    try:
        _fetch_tag_catalog()
        result = _TAG_KEY_CACHE.get(key_lower)
        if result:
            return result
        return _remember_guess(key_lower, _FALLBACK_TTL_ABSENT)
    except Exception as e:
        logger.warning("solved.ac 태그 목록 조회 실패 (%s): %s", tag_name, e)
    return _remember_guess(key_lower, _FALLBACK_TTL_UNREACHABLE)


def _build_tier_key_map() -> dict[int, str]:
    codes = [
        "b5","b4","b3","b2","b1",
        "s5","s4","s3","s2","s1",
        "g5","g4","g3","g2","g1",
        "p5","p4","p3","p2","p1",
        "d5","d4","d3","d2","d1",
        "r5","r4","r3","r2","r1",
    ]
    return {i + 1: codes[i] for i in range(len(codes))}
