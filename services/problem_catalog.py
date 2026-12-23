"""문제 목록 수집 — 세 사이트의 문제를 DB(problems)에 담고, 일주일마다 새 문제를 더한다.

앱을 열 때 `/api/problems/update` 가 부른다. 백준은 요청 하나에 50문제라 처음 모으는 데 십 분 넘게 걸린다.
처음 한 번은 직접 실행한다.

    python -m services.problem_catalog
"""

import logging
import sys
import time
from datetime import UTC, datetime, timedelta

import requests

import clients as api_client
import db
from definitions.platforms import PLATFORM_LABELS, PLATFORMS, build_unsupported_platform_error

logger = logging.getLogger("uvicorn.error")

_UPDATE_INTERVAL = timedelta(days=7)
# 확인하는 중이거나 확인에 실패한 목록을 다시 확인하기까지의 시간.
_RETRY_INTERVAL = timedelta(minutes=10)

# 화면이 부른 확인 한 번에 읽는 백준 목록의 쪽 수. 남은 문제는 다음 확인이 이어서 읽는다.
_BOJ_PAGES_PER_CHECK = 40
# 새 백준 문제는 난이도와 태그가 며칠 뒤에 붙는다. 확인할 때마다 저장된 가장 큰 번호에서 이만큼 앞부터 다시 읽는다.
_BOJ_RECHECK_NUMBERS = 250
# solved.ac 의 호출 한도는 1분에 600 단위고 검색 하나가 3 단위다.
_BOJ_REQUEST_DELAY_SECONDS = 0.4
_BOJ_MAX_ATTEMPTS = 5
_BOJ_RETRY_DELAY_SECONDS = 5


def update_due_catalogs() -> dict[str, int]:
    """확인할 때가 된 사이트만 확인한다. 사이트마다 새로 더한 문제 수를 돌려주고, 실패한 사이트는 뺀다."""
    added_by_platform = {}
    for platform in PLATFORMS:
        now = datetime.now(UTC)
        if not db.claim_problem_catalog(platform, now.isoformat(), (now + _RETRY_INTERVAL).isoformat()):
            continue
        try:
            added, is_complete = update_catalog(platform, _BOJ_PAGES_PER_CHECK)
        except Exception as e:  # noqa: BLE001 항목별 처리(다음 사이트는 이어서 확인한다)
            logger.warning("%s 문제 목록 확인 실패: %s", platform, e)
            continue
        added_by_platform[platform] = added
        if is_complete:
            db.schedule_problem_catalog(platform, (now + _UPDATE_INTERVAL).isoformat())
    return added_by_platform


def update_catalog(platform: str, boj_page_limit: int | None = None) -> tuple[int, bool]:
    """(새로 더한 수, 끝까지 읽었는지). 백준만 boj_page_limit 쪽에서 멈출 수 있다."""
    if platform == "boj":
        return _update_boj_catalog(boj_page_limit)
    if platform == "codeforces":
        return db.save_problems(platform, api_client.list_codeforces_problems()), True
    if platform == "leetcode":
        return db.save_problems(platform, api_client.list_leetcode_problems()), True
    raise build_unsupported_platform_error(platform)


def _read_boj_page(last_problem_id: int) -> list[dict]:
    """그 번호 다음 문제 한 쪽. 수백 번 이어 부르는 동안 가끔 끊겨서, 연결 오류와 429·5xx 는 쉬었다가 다시 읽는다."""
    attempt = 1
    while True:
        try:
            return api_client.list_boj_problems_after(last_problem_id)
        except requests.RequestException as e:
            status = None if e.response is None else e.response.status_code
            is_temporary = status is None or status == 429 or status >= 500
            if not is_temporary or attempt == _BOJ_MAX_ATTEMPTS:
                raise
            logger.warning("백준 문제 목록 읽기 실패 (시도 %d/%d): %s", attempt, _BOJ_MAX_ATTEMPTS, e)
        time.sleep(_BOJ_RETRY_DELAY_SECONDS * 2 ** (attempt - 1))
        attempt += 1


def _update_boj_catalog(page_limit: int | None) -> tuple[int, bool]:
    """저장된 최근 문제부터 번호순으로 끝까지 읽는다. 중간에 끊겨도 다음 확인이 거기서 이어진다."""
    added = page_count = 0
    last_problem_id = max(db.get_highest_problem_id("boj") - _BOJ_RECHECK_NUMBERS, 0)
    while page_limit is None or page_count < page_limit:
        problems = _read_boj_page(last_problem_id)
        if not problems:
            return added, True
        added += db.save_problems("boj", problems)
        last_problem_id = problems[-1]["problem_id"]
        page_count += 1
        time.sleep(_BOJ_REQUEST_DELAY_SECONDS)
    return added, False


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    exit_code = 0
    for platform in PLATFORMS:
        started_at = time.monotonic()
        try:
            added, _ = update_catalog(platform)
        except Exception as e:  # noqa: BLE001 항목별 처리(다음 사이트는 이어서 모은다)
            logger.warning("%s 문제 목록 수집 실패: %s", platform, e)
            exit_code = 1
            continue
        db.schedule_problem_catalog(platform, (datetime.now(UTC) + _UPDATE_INTERVAL).isoformat())
        print(f"{PLATFORM_LABELS[platform]}: 새 문제 {added}개, {time.monotonic() - started_at:.0f}초", flush=True)
    return exit_code


if __name__ == "__main__":
    sys.exit(main())
