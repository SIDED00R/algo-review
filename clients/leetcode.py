"""LeetCode 클라이언트 — 공개 GraphQL 로 문제 목록·본문·태그를, 로그인 세션 쿠키로 내 제출을 읽는다.

문제 식별자는 titleSlug("two-sum")다. 번호(questionFrontendId)는 스냅샷으로 slug 에 대응한다.
문제 목록 스냅샷은 questionList 를 100개씩 넘겨 받아(상한이 100 이다) 구 REST 의 풀이 수와 합친다 —
42 요청이라 프로세스 캐시 외에 api_cache 에 하루 동안 저장한다.
"""

import logging
import re
import threading
import time

import requests
from bs4 import BeautifulSoup

import db
from clients.errors import ProblemNotFoundError, ProblemSearchError, UpstreamUnavailableError
from clients.http_headers import BROWSER_USER_AGENT
from difficulty_levels import get_leetcode_difficulty_label

logger = logging.getLogger("uvicorn.error")

LEETCODE_GRAPHQL = "https://leetcode.com/graphql"
LEETCODE_PROBLEMS_ALL = "https://leetcode.com/api/problems/all/"
LEETCODE_HEADERS = {
    "User-Agent": BROWSER_USER_AGENT,
    "Content-Type": "application/json",
    "Referer": "https://leetcode.com",
}
_TIMEOUT_SECONDS = 30
_PAGE_SIZE = 100  # questionList 가 한 번에 주는 최대 개수
_REQUEST_DELAY_SECONDS = 0.3  # 연속 호출 사이 예절 간격

_DIFFICULTY_TIER = {"Easy": 1, "Medium": 2, "Hard": 3}

SNAPSHOT_CACHE_KEY = "lc:problemset:v1"
SNAPSHOT_TTL_SECONDS = 24 * 3600

# 스냅샷은 직접 관리한다(clients/codeforces.py 와 같은 규약). `_snapshot` 대입이 "준비 완료"
# 신호라 `_by_slug`·`_by_id` 를 먼저 채운 뒤 마지막에 대입한다.
_FORCE_REFRESH_COOLDOWN_SECONDS = 600
_last_force_refresh = 0.0
_snapshot_lock = threading.Lock()
_snapshot: list[dict] | None = None
_by_slug: dict[str, dict] | None = None
_by_id: dict[int, dict] | None = None

# slug → question(titleSlug) 응답. 리뷰 본문·README 섹션·뷰어가 같은 문제를 연달아 읽는다.
_QUESTION_CACHE_MAX = 300
_question_cache: dict[str, dict] = {}

_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
_URL_RE = re.compile(r"^https?://(?:www\.)?leetcode\.(?:com|cn)/problems/([^/?#]+)", re.I)

# LeetCode langSlug → 앱의 언어 select 값. 없는 슬러그는 원문 그대로 둔다(확장자는 get_file_extension 이 정한다).
_LEETCODE_LANGUAGE_NAMES = {
    "cpp": "GNU C++17",
    "python3": "Python 3",
    "python": "Python 3",
    "java": "Java",
    "kotlin": "Kotlin",
    "c": "C",
    "csharp": "C#",
    "rust": "Rust",
    "golang": "Go",
    "javascript": "JavaScript",
    "typescript": "TypeScript",
    "swift": "Swift",
    "ruby": "Ruby",
    "mysql": "MySQL",
    "mssql": "MS SQL Server",
    "postgresql": "PostgreSQL",
    "oraclesql": "Oracle SQL",
}

_QUESTION_LIST_QUERY = (
    "query($categorySlug:String,$limit:Int,$skip:Int,$filters:QuestionListFilterInput){"
    "questionList(categorySlug:$categorySlug,limit:$limit,skip:$skip,filters:$filters){"
    "totalNum data{titleSlug title questionFrontendId difficulty isPaidOnly categoryTitle "
    "topicTags{name slug}}}}"
)
_QUESTION_QUERY = (
    "query($slug:String!){question(titleSlug:$slug){"
    "questionId questionFrontendId title titleSlug difficulty categoryTitle isPaidOnly content "
    "exampleTestcases metaData codeSnippets{langSlug code} topicTags{name slug}}}"
)
_RECENT_ACCEPTED_QUERY = (
    "query($username:String!,$limit:Int!){"
    "recentAcSubmissionList(username:$username,limit:$limit){id title titleSlug timestamp lang}}"
)
_USER_STATUS_QUERY = "query{userStatus{isSignedIn username}}"
_SUBMISSION_LIST_QUERY = (
    "query($offset:Int!,$limit:Int!,$lastKey:String,$slug:String!){"
    "submissionList(offset:$offset,limit:$limit,lastKey:$lastKey,questionSlug:$slug){"
    "lastKey hasNext submissions{id statusDisplay lang timestamp title titleSlug}}}"
)
_SUBMISSION_DETAIL_QUERY = "query($id:Int!){submissionDetails(submissionId:$id){code lang{name}}}"


def normalize_leetcode_problem_reference(problem_reference: str) -> str:
    """slug 또는 문제 URL → 소문자 slug. 번호는 여기서 받지 않는다(스냅샷이 필요하다)."""
    value = (problem_reference or "").strip()
    match = _URL_RE.match(value)
    if match:
        value = match.group(1)
    value = value.strip("/").lower()
    # slug 는 숫자만으로 이뤄지지 않는다 — 번호는 get_leetcode_problem_information 가 스냅샷으로 푼다.
    if value.isdigit() or not _SLUG_RE.match(value):
        raise ValueError("LeetCode 문제는 번호, slug, 문제 URL 로 입력해주세요. 예: 175 또는 two-sum")
    return value


def build_leetcode_problem_url(problem_reference: str) -> str:
    return f"https://leetcode.com/problems/{normalize_leetcode_problem_reference(problem_reference)}/"


def _request_leetcode_graphql(query: str, variables: dict | None = None, *, cookies: dict | None = None) -> dict:
    """GraphQL 한 번. 쿠키 값은 어떤 예외 메시지에도 싣지 않는다."""
    try:
        response = requests.post(
            LEETCODE_GRAPHQL,
            json={"query": query, "variables": variables or {}},
            headers=LEETCODE_HEADERS,
            cookies=cookies,
            timeout=_TIMEOUT_SECONDS,
        )
    except requests.RequestException as e:
        raise UpstreamUnavailableError(f"LeetCode API 연결 실패 ({type(e).__name__})") from None
    if response.status_code >= 500 or response.status_code in (403, 429):
        raise UpstreamUnavailableError(f"LeetCode API 오류 (HTTP {response.status_code})")
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        raise UpstreamUnavailableError("LeetCode API 응답을 해석할 수 없습니다.")
    if payload.get("errors"):
        message = (payload["errors"][0] or {}).get("message") or "알 수 없는 오류"
        raise ValueError(f"LeetCode API 오류: {message}")
    return payload.get("data") or {}


def _build_snapshot_item(question: dict) -> dict | None:
    """questionList 항목 → 스냅샷 항목. 번호나 난이도가 없는 항목은 버린다."""
    try:
        problem_id = int(question.get("questionFrontendId"))
    except (TypeError, ValueError):
        return None
    tier = _DIFFICULTY_TIER.get(question.get("difficulty"))
    if not tier or not question.get("titleSlug"):
        return None
    tags = question.get("topicTags") or []
    return {
        "slug": question["titleSlug"],
        "id": problem_id,
        "title": question.get("title") or question["titleSlug"],
        "tier": tier,
        "difficulty": question["difficulty"],
        "paid": bool(question.get("isPaidOnly")),
        "category": question.get("categoryTitle") or "",
        "tags": [tag.get("name", "") for tag in tags if tag.get("name")],
        "tag_slugs": [tag.get("slug", "") for tag in tags if tag.get("slug")],
        "total_acs": 0,
    }


def _fetch_leetcode_problemset() -> list[dict]:
    """전체 문제 목록 다운로드. 페이지 하나라도 실패하면 통째로 raise — 부분 스냅샷은 설치하지 않는다."""
    items: list[dict] = []
    skip = 0
    total = None
    while total is None or skip < total:
        data = _request_leetcode_graphql(
            _QUESTION_LIST_QUERY, {"categorySlug": "", "limit": _PAGE_SIZE, "skip": skip, "filters": {}}
        )
        page = data.get("questionList") or {}
        rows = page.get("data") or []
        if total is None:
            total = int(page.get("totalNum") or 0)
        items.extend(item for item in map(_build_snapshot_item, rows) if item)
        if len(rows) < _PAGE_SIZE:
            break
        skip += _PAGE_SIZE
        time.sleep(_REQUEST_DELAY_SECONDS)
    if not items:
        raise ValueError("LeetCode 문제 목록 응답이 비어 있습니다.")

    # 풀이 수는 구 REST 에만 있다. 없으면 0 으로 두고 스냅샷은 그대로 쓴다(정렬만 무너진다).
    try:
        response = requests.get(LEETCODE_PROBLEMS_ALL, headers=LEETCODE_HEADERS, timeout=60)
        response.raise_for_status()
        accepted_count_by_slug = {
            pair["stat"]["question__title_slug"]: int(pair["stat"].get("total_acs") or 0)
            for pair in response.json().get("stat_status_pairs", [])
        }
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
        logger.warning("LeetCode 풀이 수 목록 조회 실패 — 인기순 정렬 없이 진행한다: %s", e)
        accepted_count_by_slug = {}
    for item in items:
        item["total_acs"] = accepted_count_by_slug.get(item["slug"], 0)
    return items


def _install_snapshot(items: list[dict]) -> None:
    """락을 잡은 상태에서만 부른다. `_snapshot` 대입이 마지막이어야 한다."""
    global _snapshot, _by_slug, _by_id
    _by_slug = {item["slug"]: item for item in items}
    _by_id = {item["id"]: item for item in items}
    _snapshot = items


def _load_snapshot_items() -> list[dict]:
    """api_cache(하루) → 원격 → 만료 캐시 순. 전부 실패하면 raise.

    스냅샷 42 요청을 인스턴스마다 반복하지 않으려고 api_cache 를 쓴다.
    """
    cached = db.get_cache(SNAPSHOT_CACHE_KEY, SNAPSHOT_TTL_SECONDS)
    if cached:
        return cached
    try:
        fresh = _fetch_leetcode_problemset()
    except Exception as e:
        stale = db.get_stale_cache(SNAPSHOT_CACHE_KEY)
        if stale:
            logger.warning("LeetCode 문제 목록 갱신 실패 — 만료 캐시를 쓴다: %s", e)
            return stale
        raise
    db.set_cache(SNAPSHOT_CACHE_KEY, fresh)
    return fresh


def _get_leetcode_snapshot() -> list[dict]:
    """프로세스당 1회 받아 재사용한다. 성공 후에는 락 없는 빠른 경로다."""
    if _snapshot is not None:
        return _snapshot
    with _snapshot_lock:
        if _snapshot is None:
            _install_snapshot(_load_snapshot_items())
    return _snapshot


def _try_refresh_snapshot() -> bool:
    """스냅샷에 없는 문제를 만났을 때 1회 강제 갱신. 쿨다운 안이거나 실패하면 False."""
    global _last_force_refresh
    now = time.time()
    if not _snapshot_lock.acquire(blocking=False):
        return False
    try:
        if now - _last_force_refresh < _FORCE_REFRESH_COOLDOWN_SECONDS:
            return False
        _last_force_refresh = now
        try:
            fresh = _fetch_leetcode_problemset()
        except (ValueError, AttributeError, TypeError) as e:
            logger.warning("LeetCode 스냅샷 갱신 실패 — 기존 스냅샷을 유지한다: %s", e)
            return False
        db.set_cache(SNAPSHOT_CACHE_KEY, fresh)
        _install_snapshot(fresh)
        return True
    finally:
        _snapshot_lock.release()


def reset_leetcode_caches() -> None:
    """스냅샷·강제 갱신 쿨다운·문제 응답 캐시를 기동 직후로 되돌린다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
    global _snapshot, _by_slug, _by_id, _last_force_refresh
    with _snapshot_lock:
        _snapshot = None
        _by_slug = None
        _by_id = None
        _last_force_refresh = 0.0
    _question_cache.clear()


def _find_snapshot_item(reference: str) -> dict | None:
    """번호면 by_id, 아니면 slug 로 찾는다. 형식 오류는 ValueError."""
    _get_leetcode_snapshot()
    if reference.strip().isdigit():
        return _by_id.get(int(reference))
    return _by_slug.get(normalize_leetcode_problem_reference(reference))


def _build_problem_information(item: dict) -> dict:
    return {
        "id": item["id"],
        "platform": "leetcode",
        "problem_reference": item["slug"],
        "title": item["title"],
        "tier": item["tier"],
        "tier_name": get_leetcode_difficulty_label(item["tier"]),
        "tags": list(item["tags"]),
        "url": build_leetcode_problem_url(item["slug"]),
    }


def get_leetcode_problem_information(problem_reference: str) -> dict:
    """번호·slug·URL 어느 형식이든 받아 문제 메타를 돌려준다. 없으면 ValueError."""
    item = _find_snapshot_item(problem_reference)
    if item is None and _try_refresh_snapshot():
        item = _find_snapshot_item(problem_reference)
    if item is None:
        raise ValueError(f"LeetCode 문제를 찾을 수 없습니다: {problem_reference.strip()}")
    return _build_problem_information(item)


def _fetch_leetcode_question(slug: str) -> dict | None:
    """question(titleSlug) 응답. 없는 문제는 None. 프로세스 캐시를 거친다."""
    if slug in _question_cache:
        return _question_cache[slug]
    data = _request_leetcode_graphql(_QUESTION_QUERY, {"slug": slug})
    question = data.get("question")
    if question is None:
        return None
    if len(_question_cache) >= _QUESTION_CACHE_MAX:
        _question_cache.pop(next(iter(_question_cache)))
    _question_cache[slug] = question
    return question


# 줄을 바꾸는 태그. 인라인 태그(code·em·sup)는 앞뒤 글자와 붙어야 "10^9"·"nums," 가 깨지지 않는다.
_BLOCK_TAGS = (
    "p",
    "div",
    "pre",
    "li",
    "ul",
    "ol",
    "br",
    "h1",
    "h2",
    "h3",
    "h4",
    "h5",
    "h6",
    "tr",
    "table",
    "blockquote",
)


def convert_leetcode_html_to_text(html: str) -> str:
    """본문 HTML → LLM·README 용 텍스트. <pre>(표·예제) 줄바꿈을 지키고 <sup> 앞에 ^ 를 둔다.
    번역된 HTML 에도 그대로 쓴다(routes/problem_leetcode.py)."""
    soup = BeautifulSoup(html or "", "html.parser")
    for superscript in soup.find_all("sup"):
        superscript.insert_before("^")
    for tag in soup.find_all(_BLOCK_TAGS):
        tag.insert_before("\n")
        tag.insert_after("\n")
    text = soup.get_text("")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip()


_STATEMENT_FAILURE = "문제 설명 자동 수집에 실패했습니다. 제목, 난이도, 태그 기준으로 제한적으로 분석합니다."


def get_leetcode_problem_statement(problem_reference: str) -> str:
    """LLM 리뷰용 본문 텍스트. 실패·유료(content 없음)는 실패 문자열을 돌려준다(CF 와 같은 계약)."""
    try:
        question = _fetch_leetcode_question(normalize_leetcode_problem_reference(problem_reference))
    except (ValueError, AttributeError, KeyError, RuntimeError) as e:
        logger.warning("LeetCode 문제 본문 수집 실패 (%s): %s", problem_reference, e)
        return _STATEMENT_FAILURE
    if not question or not question.get("content"):
        return _STATEMENT_FAILURE
    return convert_leetcode_html_to_text(question["content"])


def get_leetcode_problem_sections(problem_reference: str) -> dict | None:
    """README 용 섹션. LeetCode 는 입력·출력 절이 따로 없다. 실패·유료는 None (get_codeforces_problem_sections 계약)."""
    text = get_leetcode_problem_statement(problem_reference)
    if text == _STATEMENT_FAILURE:
        return None
    return {"description": text, "input": "", "output": ""}


def scrape_leetcode_problem(problem_reference: str) -> dict:
    """뷰어용 원본. 형식 오류 ValueError, 없는 문제 ProblemNotFoundError. 유료 문제는 content_html 이 빈 문자열이다.

    question_id 는 채점기 호출용 내부 번호(문제 번호 problem_id 와 다르다). example_testcases 는 예제
    인자 한 줄씩, metadata 는 함수 시그니처 JSON — clients.leetcode_judge.split_example_cases 가 쓴다.
    code_snippets 는 LeetCode langSlug → 공식 코드 스텁(에디터 초기 코드)이다."""
    slug = normalize_leetcode_problem_reference(problem_reference)
    question = _fetch_leetcode_question(slug)
    if question is None:
        raise ProblemNotFoundError(f"LeetCode 에 없는 문제입니다: {slug}")
    tier = _DIFFICULTY_TIER.get(question.get("difficulty"), 0)
    return {
        "title": question.get("title") or slug,
        "problem_id": int(question.get("questionFrontendId") or 0),
        "question_id": str(question.get("questionId") or ""),
        "difficulty": question.get("difficulty") or "",
        "tier": tier,
        "category": question.get("categoryTitle") or "",
        "is_paid_only": bool(question.get("isPaidOnly")),
        "content_html": question.get("content") or "",
        "example_testcases": question.get("exampleTestcases") or "",
        "metadata": question.get("metaData") or "",
        "code_snippets": {
            snippet["langSlug"]: snippet["code"]
            for snippet in (question.get("codeSnippets") or [])
            if snippet.get("langSlug") and snippet.get("code")
        },
        "tags": [tag.get("name", "") for tag in (question.get("topicTags") or []) if tag.get("name")],
        "url": build_leetcode_problem_url(slug),
    }


def search_leetcode_problems_by_tag(tag: str, min_tier: int, max_tier: int, exclude_references: set) -> list[dict]:
    """스냅샷 로컬 필터. tag 는 이름("Dynamic Programming")과 slug("dynamic-programming") 모두 받는다.
    유료 문제는 빼고 풀이 수 내림차순. 실패는 ProblemSearchError."""
    try:
        items = _get_leetcode_snapshot()
    except Exception as e:
        logger.warning("LeetCode 문제셋 스냅샷 조회 실패: %s", e)
        raise ProblemSearchError("LeetCode 문제 검색에 실패했습니다.") from e

    key = (tag or "").strip().lower()
    results = []
    for item in items:
        if item["paid"] or not (min_tier <= item["tier"] <= max_tier) or item["slug"] in exclude_references:
            continue
        if key not in item["tag_slugs"] and key not in [name.lower() for name in item["tags"]]:
            continue
        results.append(
            {
                "id": item["slug"],
                "problem_id": item["id"],
                "title": item["title"],
                "tier": item["tier"],
                # 배지 표시 전용 짧은 라벨. 저장 경로에는 get_leetcode_difficulty_label 을 쓴다.
                "tier_name": item["difficulty"],
                "url": build_leetcode_problem_url(item["slug"]),
            }
        )
    results.sort(key=lambda result: _by_slug[result["id"]]["total_acs"], reverse=True)
    return results


def _get_submission_metadata(slug: str) -> dict:
    """제출 행에 붙일 문제 메타. 스냅샷에 없으면(신규 문제) question 조회로 채운다."""
    item = _by_slug.get(slug) if _by_slug else None
    if item is None:
        question = _fetch_leetcode_question(slug)
        if question is None:
            return {"problem_id": 0, "title": slug, "tier": 0, "tags": []}
        item = _build_snapshot_item(question) or {"id": 0, "title": slug, "tier": 0, "tags": []}
    return {"problem_id": item["id"], "title": item["title"], "tier": item["tier"], "tags": list(item["tags"])}


def get_leetcode_user_submissions(username: str, count: int = 20, session: str | None = None) -> list[dict]:
    """AC 제출을 문제당 최신 1건씩. 세션이 없으면 공개 API 의 최근 AC 목록(최대 20, 코드 없음)."""
    username = (username or "").strip()
    if not username:
        raise ValueError("LeetCode 사용자 이름을 입력해주세요.")
    _get_leetcode_snapshot()

    if not session:
        latest = _fetch_recent_accepted_submissions(username, count)
    else:
        latest = _fetch_session_accepted_submissions(username, count, session)
    return _build_submission_rows(latest, count)


def _fetch_recent_accepted_submissions(username: str, count: int) -> dict[str, dict]:
    """공개 API 의 최근 AC 목록(최대 20, 코드 없음)."""
    latest: dict[str, dict] = {}  # slug → 제출(최신 순으로 처음 본 것)
    data = _request_leetcode_graphql(_RECENT_ACCEPTED_QUERY, {"username": username, "limit": min(max(count, 1), 20)})
    rows = data.get("recentAcSubmissionList")
    if rows is None:
        raise ValueError("LeetCode 사용자를 찾을 수 없습니다.")
    for row in rows:
        latest.setdefault(row["titleSlug"], {**row, "code": ""})
    return latest


def _fetch_session_accepted_submissions(username: str, count: int, session: str) -> dict[str, dict]:
    """로그인 세션으로 읽은 AC 제출과 그 코드."""
    latest: dict[str, dict] = {}  # slug → 제출(최신 순으로 처음 본 것)
    cookies = {"LEETCODE_SESSION": session}
    status = _request_leetcode_graphql(_USER_STATUS_QUERY, cookies=cookies).get("userStatus") or {}
    if not status.get("isSignedIn"):
        raise ValueError("LEETCODE_SESSION 이 만료됐거나 잘못됐습니다. 브라우저 쿠키를 다시 넣어주세요.")
    if status.get("username", "").lower() != username.lower():
        raise ValueError(f"세션의 계정({status.get('username')})과 입력한 사용자 이름이 다릅니다.")
    offset, last_key = 0, None
    while len(latest) < count:
        data = _request_leetcode_graphql(
            _SUBMISSION_LIST_QUERY, {"offset": offset, "limit": 20, "lastKey": last_key, "slug": ""}, cookies=cookies
        )
        page = data.get("submissionList") or {}
        rows = page.get("submissions") or []
        for row in rows:
            if row.get("statusDisplay") == "Accepted":
                latest.setdefault(row["titleSlug"], dict(row))
        if not page.get("hasNext") or not rows:
            break
        offset += 20
        last_key = page.get("lastKey")
        time.sleep(_REQUEST_DELAY_SECONDS)
    for row in list(latest.values())[:count]:
        data = _request_leetcode_graphql(_SUBMISSION_DETAIL_QUERY, {"id": int(row["id"])}, cookies=cookies)
        row["code"] = (data.get("submissionDetails") or {}).get("code") or ""
        time.sleep(_REQUEST_DELAY_SECONDS)
    return latest


def _build_submission_rows(latest: dict[str, dict], count: int) -> list[dict]:
    submissions = []
    for slug, row in list(latest.items())[:count]:
        metadata = _get_submission_metadata(slug)
        language_slug = row.get("lang") or ""
        submissions.append(
            {
                "problem_reference": slug,
                "problem_id": metadata["problem_id"],
                "title": metadata["title"] or row.get("title") or slug,
                "tier": metadata["tier"],
                "tier_name": get_leetcode_difficulty_label(metadata["tier"]),
                "tags": metadata["tags"],
                "language": _LEETCODE_LANGUAGE_NAMES.get(language_slug, language_slug),
                "code": row.get("code") or "",
                "problem_url": build_leetcode_problem_url(slug),
            }
        )
    return submissions
