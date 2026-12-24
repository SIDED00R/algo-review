import base64
import logging
import re
from urllib.parse import quote

import requests

from clients.file_extensions import convert_extension_to_language
from clients.http_headers import require_header_value

logger = logging.getLogger("uvicorn.error")

_BOJ_ROOT_NAMES = {"백준", "boj", "BOJ", "baekjoon", "Baekjoon"}


def _build_headers(token: str | None) -> dict[str, str]:
    """요청 헤더를 만든다. 헤더에 넣을 수 없는 토큰이면 ValueError."""
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = require_header_value("GitHub 토큰", f"token {token}")
    return headers


def exchange_github_code(code: str, client_id: str, client_secret: str) -> str:
    """OAuth 코드를 액세스 토큰으로 바꾼다. 토큰을 못 받으면 ValueError, 요청 실패는 예외 전파."""
    response = requests.post(
        "https://github.com/login/oauth/access_token",
        json={"client_id": client_id, "client_secret": client_secret, "code": code},
        headers={"Accept": "application/json"},
        timeout=10,
    )
    response.raise_for_status()
    data = response.json()
    token = data.get("access_token", "")
    if not token:
        raise ValueError(data.get("error_description") or "GitHub 토큰 발급 실패")
    return token


def get_github_user(token: str) -> dict:
    """토큰 주인의 계정 정보를 준다. 요청 실패는 예외 전파, 헤더에 넣을 수 없는 토큰이면 ValueError."""
    response = requests.get(
        "https://api.github.com/user",
        headers=_build_headers(token),
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def get_github_user_repositories(token: str) -> list[dict]:
    """토큰 주인이 소유한 저장소를 최근에 고친 순서로 최대 300개 준다. 예외는 get_github_user 와 같다."""
    repositories = []
    for page in range(1, 4):
        response = requests.get(
            "https://api.github.com/user/repos",
            params={"per_page": 100, "page": page, "sort": "updated", "affiliation": "owner"},
            headers=_build_headers(token),
            timeout=10,
        )
        response.raise_for_status()
        batch = response.json()
        if not batch:
            break
        repositories.extend(
            {"full_name": repository["full_name"], "private": repository["private"]} for repository in batch
        )
    return repositories


def _encode_url_path(path: str) -> str:
    """저장소 경로를 URL 경로로 인코딩한다. `/` 는 구분자로 남긴다.

    폴더명에 문제 제목이 들어가 `?`·`#` 이 섞인다. 인코딩하지 않으면 요청이 잘린 경로로 나가, 한 폴더의
    README 와 코드가 서로를 덮어쓰는데도 GitHub 는 둘 다 2xx 를 준다.
    """
    return quote(path, safe="/")


def get_github_file_sha(repository: str, path: str, token: str) -> str | None:
    """저장소에 있는 파일의 blob sha 를 준다. 파일이 없으면(404) None.

    그 외 실패(타임아웃 등)는 전파한다 — 삼키면 호출부가 sha 없이 PUT해 새 파일로 오인, GitHub 422로 이어진다.
    """
    url = f"https://api.github.com/repos/{repository}/contents/{_encode_url_path(path)}"
    response = requests.get(url, headers=_build_headers(token), timeout=10)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json().get("sha")


def push_file_to_github(repository: str, token: str, path: str, content: str, commit_message: str) -> bool:
    """파일 하나를 만들거나 덮어쓰는 커밋을 올린다. 실패하면 로그를 남기고 False."""
    url = f"https://api.github.com/repos/{repository}/contents/{_encode_url_path(path)}"
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    body = {"message": commit_message, "content": encoded}
    try:
        sha = get_github_file_sha(repository, path, token)
        if sha:
            body["sha"] = sha
        response = requests.put(url, json=body, headers=_build_headers(token), timeout=15)
        response.raise_for_status()
    except (requests.RequestException, ValueError, AttributeError) as e:
        logger.warning("GitHub 파일 push 실패 (repo=%s, path=%s): %s", repository, path, e)
        return False
    return True


def _resolve_branch_head(base: str, headers: dict) -> tuple[str, str]:
    """커밋을 올릴 브랜치 이름과 그 브랜치의 HEAD 커밋 sha 를 찾는다."""
    # 기본 브랜치를 여기서 확정해 아래 PATCH 까지 그대로 쓴다 — 다시 추측하면 실패 PATCH 를
    # 낭비하고, 폴백 조건에 걸리지 않는 응답에서 tree·commit 객체가 고아로 남는다.
    branch = "main"
    reference_response = requests.get(f"{base}/git/ref/heads/main", headers=headers, timeout=10)
    if reference_response.status_code == 404:
        # main 이 없으면 저장소에 직접 물어본다 — main/master 만 가정하면 develop 등
        # 다른 기본 브랜치에서 두 GET 이 모두 404 가 되어 원인 불명 실패로 끝난다.
        repository_response = requests.get(base, headers=headers, timeout=10)
        repository_response.raise_for_status()
        branch = repository_response.json().get("default_branch") or "master"
        reference_response = requests.get(f"{base}/git/ref/heads/{branch}", headers=headers, timeout=10)
    reference_response.raise_for_status()
    return branch, reference_response.json()["object"]["sha"]


def _create_commit(base: str, headers: dict, head_sha: str, files: list[dict], commit_message: str) -> str:
    """head_sha 위에 files 를 얹은 커밋을 만들고 그 sha 를 돌려준다. 브랜치는 옮기지 않는다."""
    commit_response = requests.get(f"{base}/git/commits/{head_sha}", headers=headers, timeout=10)
    commit_response.raise_for_status()
    base_tree_sha = commit_response.json()["tree"]["sha"]

    tree_items = [
        {"path": file["path"], "mode": "100644", "type": "blob", "content": file["content"]} for file in files
    ]
    tree_response = requests.post(
        f"{base}/git/trees",
        json={"base_tree": base_tree_sha, "tree": tree_items},
        headers=headers,
        timeout=15,
    )
    tree_response.raise_for_status()
    new_tree_sha = tree_response.json()["sha"]

    new_commit_response = requests.post(
        f"{base}/git/commits",
        json={"message": commit_message, "tree": new_tree_sha, "parents": [head_sha]},
        headers=headers,
        timeout=15,
    )
    new_commit_response.raise_for_status()
    return new_commit_response.json()["sha"]


def push_files_to_github(repository: str, token: str, files: list[dict], commit_message: str) -> bool:
    """파일 여러 개를 커밋 하나로 main(없으면 기본 브랜치)에 올린다. 실패하면 로그를 남기고 False."""
    base = f"https://api.github.com/repos/{repository}"
    try:
        headers = _build_headers(token)
        branch, head_sha = _resolve_branch_head(base, headers)
        new_commit_sha = _create_commit(base, headers, head_sha, files, commit_message)
        update_response = requests.patch(
            f"{base}/git/refs/heads/{branch}",
            json={"sha": new_commit_sha},
            headers=headers,
            timeout=10,
        )
        update_response.raise_for_status()
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
        logger.warning("GitHub 번들 push 실패 (repo=%s, files=%s): %s", repository, [file["path"] for file in files], e)
        return False
    return True


def _fetch_repository_tree(repository: str, token: str | None = None) -> list[dict]:
    """저장소 트리를 한 번에 받는다(재귀).

    GitHub 는 항목 10 만 개 / 7MB 를 넘기면 truncated=true 와 함께 트리를 자른다. 부분 결과를
    성공으로 취급하면 가져오기가 조용히 일부 문제를 누락하므로 예외로 드러낸다.
    """
    url = f"https://api.github.com/repos/{repository}/git/trees/HEAD?recursive=1"
    response = requests.get(url, headers=_build_headers(token), timeout=30)
    response.raise_for_status()
    payload = response.json()
    tree = payload.get("tree", [])
    if payload.get("truncated"):
        raise ValueError(
            f"저장소 트리가 잘렸습니다({len(tree)}개까지만 받음) — GitHub 재귀 조회 한도를 "
            "넘는 저장소입니다. 결과가 일부만 나오므로 중단합니다."
        )
    return tree


def _parse_leading_problem_number(folder: str) -> int | None:
    """폴더명 앞의 문제 번호를 뗀다. BaekjoonHub 의 `1000. A＋B` 와 이 앱의 `1000번. A+B` 를 모두 받는다.

    숫자 뒤에 `.` 이 와야 하고 그 앞의 `번` 은 있어도 된다.
    """
    match = re.match(r"(\d+)(번)?\s*\.", folder.strip())
    return int(match.group(1)) if match else None


def get_baekjoonhub_problems(repository: str, token: str | None = None) -> list[dict]:
    """BaekjoonHub 풀이를 문제마다 하나씩 `{problem_id, path, language}` 로 준다.

    트리가 잘리거나 헤더에 넣을 수 없는 토큰이면 ValueError.
    """
    tree = _fetch_repository_tree(repository, token)
    problems = {}

    for item in tree:
        if item["type"] != "blob":
            continue
        path = item["path"]
        parts = path.split("/")

        if len(parts) != 4:
            continue
        if parts[0] not in _BOJ_ROOT_NAMES:
            continue

        filename = parts[3]
        if filename == "README.md":
            continue

        problem_id = _parse_leading_problem_number(parts[2])
        if problem_id is None:
            continue

        if problem_id not in problems:
            problems[problem_id] = {
                "problem_id": problem_id,
                "path": path,
                "language": convert_extension_to_language(filename),
            }

    return list(problems.values())


def get_raw_github_content(repository: str, path: str, token: str | None = None) -> str:
    """기본 브랜치에 있는 파일의 내용을 준다. 요청 실패는 예외 전파, 헤더에 넣을 수 없는 토큰이면 ValueError."""
    url = f"https://raw.githubusercontent.com/{repository}/HEAD/{_encode_url_path(path)}"
    response = requests.get(url, headers=_build_headers(token), timeout=10)
    response.raise_for_status()
    return response.text
