"""기존 리뷰 기록의 problem_statement 를 백필한다.

소스: BOJ 는 GitHub 저장소 README(push 한 문제만), CF 는 codeforces.com 재수집.

기본은 dry-run 이다. `--apply` 를 줘야 DB 에 쓴다.

    python backfill_statements.py                      # 전체 dry-run
    python backfill_statements.py --platform boj        # BOJ 만 dry-run
    python backfill_statements.py --apply               # 실제 기록
"""

import argparse
import re
import sys
import time

import requests
from bs4 import BeautifulSoup
from sqlalchemy import make_url  # db/connection.py 와 같은 경로로 맞춘다
from sqlalchemy.exc import ArgumentError

import clients as api_client
import db
from config import Settings
from routes.problem_resolve import is_scrape_failure

# CF 는 공격적인 스크래핑을 차단한다 — 문제 사이에 쉰다.
CODEFORCES_DELAY_SECONDS = 1.5
# 이보다 짧으면 본문으로 보지 않는다. 실패 문자열은 is_scrape_failure 가 먼저 걸러내고,
# 이 길이 검사는 본문이 한두 줄뿐인 README 같은 잔여 케이스를 막는다.
MIN_STATEMENT_LENGTH = 40

_SECTION_TO_LABEL = {"문제 설명": "문제", "입력": "입력", "출력": "출력"}


def _convert_to_plain_text(markup: str) -> str:
    """BaekjoonHub README 는 본문을 HTML(`<p>`, `<sup>` …)로 담는다 — 태그를 벗긴다.

    이 앱의 build_readme 가 쓴 본문에는 태그가 없다.
    """
    if "<" not in markup:
        return markup.strip()
    return BeautifulSoup(markup, "html.parser").get_text(separator="\n", strip=True)


def parse_readme_sections(markdown: str) -> str:
    """README 에서 문제 본문 섹션만 뽑아 `【문제】…【입력】…【출력】` 한 덩어리로 조립한다.

    두 형식을 받는다.
    - 이 앱의 `build_readme`: `## 문제 설명` / `## 입력` / `## 출력`, 태그 없음
    - BaekjoonHub: `### 문제 설명` / `### 입력 ` / `### 출력 `, 본문이 HTML, 헤더 뒤 공백 있음

    get_problem_statement 의 세 섹션 부분과 같은 형태다(채점 안내와 예제는 없다).
    리뷰 섹션·머리말은 라벨 화이트리스트로 걸러진다.
    """
    parts = []
    # `##` 또는 `###` 헤더로 자른다. `#` 하나(문서 제목)는 건드리지 않는다.
    chunks = re.split(r"^#{2,3}[ \t]+(.+?)[ \t]*$", markdown, flags=re.M)
    # chunks = [머리말, 제목1, 본문1, 제목2, 본문2, ...]
    for i in range(1, len(chunks) - 1, 2):
        label = _SECTION_TO_LABEL.get(chunks[i].strip())
        if not label:
            continue
        body = _convert_to_plain_text(chunks[i + 1])
        if body:
            parts.append("【" + label + "】\n" + body)
    return "\n\n".join(parts)


def get_reason_bucket(reason: str) -> str:
    """건너뛴 이유를 요약용 범주로 줄인다.

    괄호·콜론 앞까지만 남긴다.
    """
    for separator in (" (", ": "):
        if separator in reason:
            return reason.split(separator, 1)[0]
    return reason


def fetch_boj_statement(
    problem: dict, repository: str, token: str, readme_paths: dict[int, list[str]]
) -> tuple[str, str]:
    """GitHub README 에서 BOJ 본문을 읽는다. (본문, 사유) 를 반환하고 실패 시 본문은 빈 문자열.

    BaekjoonHub 경로는 공백을 U+2005 로, 특수문자를 전각으로 바꾸고 `번` 을 붙이지 않으며,
    티어 폴더도 저장 당시 값이라 DB 와 다를 수 있다. 번호로 트리에서 찾는다. 같은 문제에
    폴더가 둘 있을 수 있고(앱이 올린 것 + BaekjoonHub 것) 본문이 나오는 첫 번째를 쓴다.
    """
    try:
        problem_id = int(problem["problem_reference"])
    except (TypeError, ValueError):
        return "", "BOJ 문제 번호가 숫자가 아니다"

    candidates = readme_paths.get(problem_id, [])
    if not candidates:
        return "", "저장소에 README 가 없다"

    for path in candidates:
        try:
            markdown = api_client.get_raw_github_content(repository, path, token)
        except Exception:  # noqa: BLE001 재시도 루프
            continue
        statement = parse_readme_sections(markdown)
        if statement:
            return statement, path
    return "", "README 는 있으나 문제 설명 섹션이 비었다: " + candidates[0]


def fetch_codeforces_statement(problem: dict) -> tuple[str, str]:
    scraped = api_client.get_codeforces_problem_statement(problem["problem_reference"])
    if is_scrape_failure(scraped):
        return "", "codeforces.com 수집 실패"
    return scraped, "codeforces.com"


def get_db_target_label() -> str:
    """접속 대상 DB 를 비밀 없이 한 줄로 표기한다."""
    try:
        return make_url(Settings().sqlalchemy_url).render_as_string(hide_password=True)
    except (ValueError, OSError, ArgumentError) as e:
        return "DB 대상 판별 실패: " + str(e)


def _configure_utf8_stdout() -> None:
    # 출력에 cp949 로 인코딩할 수 없는 문자(em dash 등)가 있다.
    # Windows 콘솔 기본 코드페이지는 cp949 다.
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass  # 인코딩을 바꿀 수 없는 stdout(StringIO 로 갈아 끼웠거나 None)은 그대로 쓴다


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--platform", choices=["boj", "codeforces"], help="지정하지 않으면 둘 다")
    parser.add_argument("--apply", action="store_true", help="실제로 DB 에 쓴다. 없으면 dry-run")
    parser.add_argument("--limit", type=int, help="처리할 문제 수 상한(시험 실행용)")
    return parser.parse_args()


def _load_boj_readme_source(problems: list[dict]) -> tuple[str, str, dict[int, list[str]]]:
    """(저장소, 토큰, 문제 번호 → README 경로 후보). BOJ 문제가 없거나 연결이 없으면 빈 값이다."""
    repository = token = ""
    readme_paths: dict[int, list[str]] = {}
    if any(problem["platform"] == "boj" for problem in problems):
        github_settings = db.get_github_settings() or {}
        repository = github_settings.get("target_repository") or ""
        token = github_settings.get("access_token") or ""
        if not (repository and token):
            print("경고: GitHub 연결·저장소가 없어 BOJ 는 건너뜁니다 (이 스크립트의 BOJ 소스는 README 뿐입니다).\n")
        else:
            # 트리는 한 번만 받는다. 폴더명 규칙이 문제마다 달라 개별 경로 요청은
            # 대부분 404 가 된다.
            try:
                readme_paths = api_client.get_boj_readme_paths(repository, token)
                print("저장소 BOJ README " + str(len(readme_paths)) + "개 확인\n")
            except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
                print("경고: 저장소 트리를 받지 못했습니다 (" + str(e) + ") — BOJ 는 건너뜁니다.\n")
    return repository, token, readme_paths


def _fetch_statement(problem: dict, repository: str, token: str, readme_paths: dict[int, list[str]]) -> tuple[str, str]:
    """(본문, 사유). 저장할 수 없는 본문이면 본문은 빈 문자열이다."""
    # 문제 단위로 HTTP 수집·파싱 예외를 잡아 SKIP 사유로 집계한다.
    # DB 쓰기 실패는 여기서 잡지 않고 스크립트를 중단시킨다.
    try:
        if problem["platform"] == "boj":
            if not (repository and token):
                statement, source = "", "GitHub 미연결"
            elif not readme_paths:
                statement, source = "", "저장소에 BOJ README 가 없다"
            else:
                statement, source = fetch_boj_statement(problem, repository, token, readme_paths)
        else:
            statement, source = fetch_codeforces_statement(problem)
            time.sleep(CODEFORCES_DELAY_SECONDS)
    except Exception as e:  # noqa: BLE001 항목별 처리
        statement, source = "", "처리 중 예외: " + type(e).__name__

    # resolve_statement 는 저장된 값이 있으면 무조건 그것을 우선한다.
    # 저장 직전에 한 번 더 막는다.
    if statement and (is_scrape_failure(statement) or len(statement) < MIN_STATEMENT_LENGTH):
        source = "본문이 너무 짧거나 실패 문자열 (" + str(len(statement)) + "자)"
        statement = ""
    return statement, source


def _store_statement(problem: dict, label: str, statement: str, source: str, apply: bool) -> int:
    """apply 면 DB 에 쓰고, 아니면 쓸 행 수만 출력한다. 쓴 행 수를 돌려준다."""
    if apply:
        row_count = db.set_problem_statement(problem["platform"], problem["problem_reference"], statement)
        print(
            "  OK    "
            + label.ljust(24)
            + " "
            + str(len(statement)).rjust(5)
            + "자 · 행 "
            + str(row_count)
            + "개 · "
            + source
        )
        return row_count
    print(
        "  OK    "
        + label.ljust(24)
        + " "
        + str(len(statement)).rjust(5)
        + "자 · 행 "
        + str(problem["empty_rows"])
        + "개 예정 · "
        + source
    )
    return 0


def _print_summary(filled: int, skipped: int, rows_written: int, reasons: dict[str, int], apply: bool) -> None:
    print("\n복구 가능 " + str(filled) + "개 / 건너뜀 " + str(skipped) + "개")
    if apply:
        print("갱신한 행 " + str(rows_written) + "개")
    else:
        print("실제로 쓰려면 --apply 를 붙여 다시 실행하세요.")
    if reasons:
        print("\n건너뛴 이유:")
        for reason, count in sorted(reasons.items(), key=lambda item: -item[1]):
            print("  " + str(count).rjust(4) + "개  " + reason)


def main() -> int:
    _configure_utf8_stdout()
    arguments = _parse_arguments()

    mode = "APPLY" if arguments.apply else "DRY-RUN"
    # 접속 대상을 가장 먼저 찍는다 — config 의 env_file 은 CWD 상대 경로라, 리포 루트가
    # 아닌 곳에서 돌리면 조용히 로컬 SQLite 로 붙는다.
    print("[" + mode + "] " + get_db_target_label())

    problems = db.get_problems_missing_statement(arguments.platform)
    if arguments.limit is not None:
        problems = problems[: arguments.limit]
    if not problems:
        print("문제 설명이 빈 기록이 없습니다.")
        return 0

    repository, token, readme_paths = _load_boj_readme_source(problems)

    github_label = " · GitHub " + repository if repository else ""
    print("[" + mode + "] 대상 문제 " + str(len(problems)) + "개" + github_label + "\n")

    filled = skipped = rows_written = 0
    reasons: dict[str, int] = {}

    for problem in problems:
        label = problem["platform"] + "/" + problem["problem_reference"]
        statement, source = _fetch_statement(problem, repository, token, readme_paths)

        if not statement:
            skipped += 1
            bucket = get_reason_bucket(source)
            reasons[bucket] = reasons.get(bucket, 0) + 1
            print("  SKIP  " + label.ljust(24) + " " + source)
            continue

        filled += 1
        rows_written += _store_statement(problem, label, statement, source, arguments.apply)

    _print_summary(filled, skipped, rows_written, reasons, arguments.apply)
    return 0


if __name__ == "__main__":
    sys.exit(main())
