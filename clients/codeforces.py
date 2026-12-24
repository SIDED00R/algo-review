"""Codeforces API 클라이언트 — 문제 메타와 목록, 유저 정보와 제출을 읽는다. 문제 페이지 수집은 codeforces_problem 이다."""

import base64
import hashlib
import random
import re
import time
from dataclasses import dataclass
from urllib.parse import urlencode

import requests

from clients.errors import UpstreamUnavailableError
from clients.http_headers import BROWSER_USER_AGENT
from clients.problem_snapshot import ProblemSnapshot
from definitions.difficulty_levels import get_codeforces_rating_label
from timestamps import convert_epoch_to_iso

_CODEFORCES_API_BASE = "https://codeforces.com/api"

# 이 번호부터는 gym 대회다(실측). static/js/problem-display.js 의 FIRST_GYM_CONTEST_ID 와 함께 바꾼다.
_FIRST_GYM_CONTEST_ID = 100_001

CODEFORCES_HEADERS = {
    "User-Agent": BROWSER_USER_AGENT,
    "Accept-Language": "en-US,en;q=0.9",
}


def normalize_codeforces_problem_reference(problem_reference: str) -> tuple[int, str]:
    """'4A', '4/A' 를 (대회 번호, 대문자 인덱스)로 나눈다. 형식이 다르면 ValueError."""
    match = re.match(r"^\s*(\d+)\s*[-/_ ]?\s*([A-Za-z][A-Za-z0-9]*)\s*$", problem_reference or "")
    if not match:
        raise ValueError("Codeforces 문제는 '4A' 또는 '4/A' 형식으로 입력해주세요.")
    contest_id = int(match.group(1))
    index = match.group(2).upper()
    return contest_id, index


def build_codeforces_problem_url(problem_reference: str) -> str:
    """문제 페이지 URL 을 만든다. 형식이 다르면 ValueError.

    문제집(/problemset) 주소는 대회나 gym 에만 있는 문제를 열지 못한다(실측).
    """
    contest_id, index = normalize_codeforces_problem_reference(problem_reference)
    section = "gym" if contest_id >= _FIRST_GYM_CONTEST_ID else "contest"
    return f"https://codeforces.com/{section}/{contest_id}/problem/{index}"


def get_codeforces_problem_information(problem_reference: str) -> dict:
    """문제 메타를 준다. 형식 오류와 없는 문제는 ValueError, 연결 실패와 상류 장애는 UpstreamUnavailableError."""
    contest_id, index = normalize_codeforces_problem_reference(problem_reference)
    problem = _snapshot.get().problem_by_key.get((contest_id, index))
    # 스냅샷을 받은 뒤 새로 열린 대회의 문제일 수 있다.
    if not problem and _snapshot.try_refresh():
        problem = _snapshot.get().problem_by_key.get((contest_id, index))
    if not problem:
        raise ValueError(f"Codeforces 문제를 찾을 수 없습니다: {contest_id}{index}")

    rating = problem.get("rating")
    rating_label = get_codeforces_rating_label(rating)
    return {
        "id": 0,
        "platform": "codeforces",
        "problem_reference": f"{contest_id}{index}",
        "title": problem.get("name", f"Problem {contest_id}{index}"),
        "tier": 0,
        "tier_name": rating_label,
        "tags": problem.get("tags", []),
        "url": build_codeforces_problem_url(f"{contest_id}{index}"),
    }


def _request_codeforces_api(
    method_name: str, parameters: dict | None = None, api_key: str | None = None, api_secret: str | None = None
) -> dict:
    parameters = {name: value for name, value in (parameters or {}).items() if value is not None}
    parameters["lang"] = "en"

    if api_key and api_secret:
        parameters = _sign_parameters(method_name, parameters, api_key, api_secret)

    # 쿼리스트링에 apiKey·apiSig 가 들어 있고 requests 예외 메시지는 요청 URL 전문을
    # 포함한다 — 이 함수를 나가는 예외는 전부 원문 없는 ValueError 로 치환한다.
    try:
        response = requests.get(
            f"{_CODEFORCES_API_BASE}/{method_name}",
            params=parameters,
            headers=CODEFORCES_HEADERS,
            timeout=30,
        )
    except requests.RequestException as e:
        raise UpstreamUnavailableError(f"Codeforces API 연결 실패 ({type(e).__name__})") from None
    return _parse_api_response(response)


def _sign_parameters(method_name: str, parameters: dict, api_key: str, api_secret: str) -> dict:
    now = int(time.time())
    random_prefix = f"{random.randint(0, 999999):06d}"
    signed_parameters = {**parameters, "apiKey": api_key, "time": now}
    sorted_items = sorted((str(name), str(value)) for name, value in signed_parameters.items())
    query = urlencode(sorted_items)
    signature_base = f"{random_prefix}/{method_name}?{query}#{api_secret}"
    api_signature = random_prefix + hashlib.sha512(signature_base.encode("utf-8")).hexdigest()
    signed_parameters["apiSig"] = api_signature
    return signed_parameters


def _parse_api_response(response: requests.Response) -> dict:
    try:
        payload = response.json()
    except ValueError:
        payload = None
    if not isinstance(payload, dict):
        # 점검 페이지·프록시가 배열이나 문자열을 줄 수 있다 — dict 가 아니면 없는 것으로 본다.
        payload = None
    status = response.status_code
    comment = payload.get("comment") if payload else None
    if status >= 500 or status in (403, 429):
        # 상태코드를 comment 보다 먼저 본다 — CF 는 레이트리밋·점검 응답에도 comment 를 실어 준다.
        raise UpstreamUnavailableError(f"Codeforces API 오류 (HTTP {status})")
    if 400 <= status < 500 and comment:
        # CF 가 준 메시지를 그대로 쓴다 — 요청 URL 을 담지 않아 서명이 새지 않는다.
        raise ValueError(comment)
    if status >= 400:
        raise ValueError(f"Codeforces API 오류 (HTTP {status})")
    if payload is None or payload.get("status") != "OK":
        raise UpstreamUnavailableError("Codeforces API 응답을 해석할 수 없습니다.")
    result = payload.get("result")
    if result is None:
        raise UpstreamUnavailableError("Codeforces API 응답에 result 가 없습니다.")
    return result


@dataclass(frozen=True)
class _Problemset:
    solved_count_by_problem: dict[tuple[int, str], int]
    problem_by_key: dict[tuple[int, str], dict]


def _fetch_codeforces_problemset() -> _Problemset:
    """problemset.problems 전체 다운로드. 빈 응답은 UpstreamUnavailableError 로 올려 스냅샷에 남지 않게 한다."""
    result = _request_codeforces_api("problemset.problems")
    problems = result.get("problems", [])
    if not problems:
        raise UpstreamUnavailableError("Codeforces problemset 응답이 비어 있습니다.")
    solved_count_by_problem = {}
    for statistic in result.get("problemStatistics", []):
        contest_id = statistic.get("contestId")
        index = statistic.get("index")
        if not contest_id or not index:
            continue
        solved_count_by_problem[(contest_id, index)] = statistic.get("solvedCount", 0)
    return _Problemset(solved_count_by_problem, _build_lookup(problems))


def _build_lookup(problems: list[dict]) -> dict[tuple[int, str], dict]:
    lookup = {}
    for problem in problems:
        contest_id = problem.get("contestId")
        index = str(problem.get("index", "")).upper()
        if contest_id and index:
            lookup[(contest_id, index)] = problem
    return lookup


_snapshot = ProblemSnapshot("Codeforces", load=_fetch_codeforces_problemset, fetch=_fetch_codeforces_problemset)


def reset_codeforces_problemset() -> None:
    """스냅샷과 갱신 쿨다운을 기동 직후로 되돌린다. 테스트에서 앱을 새로 띄운 상태로 시작할 때 쓴다."""
    _snapshot.clear()


def get_codeforces_user_information(handle: str) -> dict:
    """유저 정보를 준다. 없는 유저는 ValueError."""
    users = _request_codeforces_api("user.info", {"handles": handle})
    if not users:
        raise ValueError("Codeforces 유저를 찾을 수 없습니다.")
    return users[0]


def get_codeforces_user_submissions(
    handle: str, count: int = 1000, api_key: str | None = None, api_secret: str | None = None
) -> list[dict]:
    """최근 제출 count 개에서 맞은 것을 문제당 최신 한 건씩 준다. 키와 시크릿이 있어야 코드가 실린다."""
    result = _request_codeforces_api(
        "user.status",
        {"handle": handle, "from": 1, "count": count, "includeSources": "true" if api_key and api_secret else None},
        api_key=api_key,
        api_secret=api_secret,
    )
    submissions = []
    seen = set()
    for submission in result:
        if submission.get("verdict") != "OK":
            continue
        problem = submission.get("problem") or {}
        contest_id = problem.get("contestId")
        index = str(problem.get("index", "")).upper()
        if not contest_id or not index:
            continue
        problem_reference = f"{contest_id}{index}"
        if problem_reference in seen:
            continue
        seen.add(problem_reference)
        submissions.append(
            {
                "problem_reference": problem_reference,
                "title": problem.get("name", problem_reference),
                "tier_name": get_codeforces_rating_label(problem.get("rating")),
                "tags": problem.get("tags", []),
                "language": submission.get("programmingLanguage", ""),
                "code": _decode_submission_source(submission),
                "solved_at": convert_epoch_to_iso(submission.get("creationTimeSeconds")),
                "problem_url": build_codeforces_problem_url(problem_reference),
            }
        )
    return submissions


def _decode_submission_source(submission: dict) -> str:
    """제출 코드. 키 없이 조회한 제출에는 코드가 없어 빈 문자열이다."""
    source = base64.b64decode(submission.get("sourceBase64") or "").decode("utf-8", errors="replace")
    # CF 는 줄바꿈을 CRLF 로 준다. 에디터에서 낸 코드와 같은 LF 로 저장한다.
    return source.replace("\r\n", "\n")


def list_codeforces_problems() -> list[dict]:
    """문제 목록 전체를 db.save_problems 형식으로. 스냅샷이 아니라 지금 목록을 새로 읽는다."""
    problemset = _fetch_codeforces_problemset()
    return [
        {
            "problem_reference": f"{contest_id}{index}",
            "problem_id": 0,
            "title": problem.get("name") or f"{contest_id}{index}",
            "level": problem.get("rating") or 0,
            "tags": problem.get("tags", []),
            "tag_keys": problem.get("tags", []),
            "solved_count": problemset.solved_count_by_problem.get((contest_id, index), 0),
        }
        for (contest_id, index), problem in problemset.problem_by_key.items()
    ]
