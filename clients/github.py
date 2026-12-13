import base64
import logging
import re
from urllib.parse import quote

import requests

from clients.file_extensions import convert_extension_to_language

logger = logging.getLogger("uvicorn.error")


def exchange_github_code(code: str, client_id: str, client_secret: str) -> str:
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
    response = requests.get(
        "https://api.github.com/user",
        headers={"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"},
        timeout=10,
    )
    response.raise_for_status()
    return response.json()


def get_github_user_repositories(token: str) -> list[dict]:
    repositories = []
    for page in range(1, 4):
        response = requests.get(
            "https://api.github.com/user/repos",
            params={"per_page": 100, "page": page, "sort": "updated", "affiliation": "owner"},
            headers={"Authorization": f"token {token}", "Accept": "application/vnd.github.v3+json"},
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

    폴더명에 문제 제목이 그대로 들어가므로(routes.repository_upload.build_solution_target) `?` `#`
    같은 URL 구조 문자가 경로에 섞인다. 인코딩하지 않으면 `?` 뒤는 쿼리스트링, `#` 뒤는
    프래그먼트로 해석되어 요청이 **잘린 경로**로 나간다. push_solution 은 README 와 코드를
    각각 PUT 하므로 둘이 같은 잘린 경로를 가리키고, 뒤에 올라간 것이 앞을 덮어쓴다.
    GitHub 는 양쪽 모두 2xx 를 주기 때문에 호출부는 성공으로 집계한다.
    """
    return quote(path, safe="/")


def get_github_file_sha(repository: str, path: str, token: str) -> str | None:
    """파일이 없으면(404) None. 그 외 실패(타임아웃 등)는 전파한다 —
    삼키면 호출부가 sha 없이 PUT해 새 파일로 오인, GitHub 422로 이어진다."""
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"token {token}",
    }
    url = f"https://api.github.com/repos/{repository}/contents/{_encode_url_path(path)}"
    response = requests.get(url, headers=headers, timeout=10)
    if response.status_code == 404:
        return None
    response.raise_for_status()
    return response.json().get("sha")


def push_file_to_github(repository: str, token: str, path: str, content: str, commit_message: str) -> bool:
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"token {token}",
    }
    url = f"https://api.github.com/repos/{repository}/contents/{_encode_url_path(path)}"
    encoded = base64.b64encode(content.encode("utf-8")).decode("ascii")
    try:
        sha = get_github_file_sha(repository, path, token)
        body = {"message": commit_message, "content": encoded}
        if sha:
            body["sha"] = sha
        response = requests.put(url, json=body, headers=headers, timeout=15)
        response.raise_for_status()
        return True
    except (requests.RequestException, ValueError, AttributeError) as e:
        logger.warning("GitHub 파일 push 실패 (repo=%s, path=%s): %s", repository, path, e)
        return False


def _resolve_branch_head(base: str, headers: dict) -> tuple[str, str]:
    """(기본 브랜치, 그 브랜치의 HEAD 커밋 sha)."""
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
    headers = {
        "Accept": "application/vnd.github.v3+json",
        "Authorization": f"token {token}",
    }
    base = f"https://api.github.com/repos/{repository}"
    try:
        branch, head_sha = _resolve_branch_head(base, headers)
        new_commit_sha = _create_commit(base, headers, head_sha, files, commit_message)
        update_response = requests.patch(
            f"{base}/git/refs/heads/{branch}",
            json={"sha": new_commit_sha},
            headers=headers,
            timeout=10,
        )
        update_response.raise_for_status()
        return True
    except (requests.RequestException, ValueError, KeyError, TypeError, AttributeError) as e:
        logger.warning("GitHub 번들 push 실패 (repo=%s, files=%s): %s", repository, [file["path"] for file in files], e)
        return False


BOJ_ROOT_NAMES = {"백준", "boj", "BOJ", "baekjoon", "Baekjoon"}


def fetch_repository_tree(repository: str, token: str | None = None) -> list[dict]:
    """저장소 트리를 한 번에 받는다(재귀). BaekjoonHub import 와 백필이 공유한다.

    GitHub 는 항목 10 만 개 / 7MB 를 넘기면 truncated=true 와 함께 트리를 자른다. 부분 결과를
    성공으로 취급하면 가져오기·백필이 조용히 일부 문제를 누락하므로 예외로 드러낸다."""
    headers = {"Accept": "application/vnd.github.v3+json"}
    if token:
        headers["Authorization"] = f"token {token}"

    url = f"https://api.github.com/repos/{repository}/git/trees/HEAD?recursive=1"
    response = requests.get(url, headers=headers, timeout=30)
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
    """폴더명 앞의 문제 번호를 뗀다. `1000. A＋B` 와 `1000번. A+B` 를 모두 받는다.

    숫자 뒤에 `.` 이 와야 하고 그 앞의 `번` 은 있어도 된다.
    """
    match = re.match(r"(\d+)(번)?\s*\.", folder.strip())
    return int(match.group(1)) if match else None


def get_boj_readme_paths(repository: str, token: str | None = None) -> dict[int, list[str]]:
    """BOJ 문제 번호 → README.md 경로 후보 목록.

    BaekjoonHub 경로는 공백을 U+2005 로, 특수문자를 전각으로 바꾸고 `번` 을 붙이지 않으며,
    티어 폴더도 저장 당시 값이라 DB 와 다를 수 있다. 번호로 트리를 뒤진다.

    같은 문제에 폴더가 둘 있을 수 있다(BaekjoonHub 것 + 이 앱이 올린 것). 둘 다 돌려주고
    호출자가 본문이 나오는 것을 고르게 한다.
    """
    paths: dict[int, list[str]] = {}
    for item in fetch_repository_tree(repository, token):
        if item.get("type") != "blob":
            continue
        parts = item["path"].split("/")
        if len(parts) != 4 or parts[0] not in BOJ_ROOT_NAMES or parts[3] != "README.md":
            continue
        problem_id = _parse_leading_problem_number(parts[2])
        if problem_id is None:
            continue
        paths.setdefault(problem_id, []).append(item["path"])
    return paths


def get_baekjoonhub_problems(repository: str, token: str | None = None) -> list[dict]:
    tree = fetch_repository_tree(repository, token)
    problems = {}

    for item in tree:
        if item["type"] != "blob":
            continue
        path = item["path"]
        parts = path.split("/")

        if len(parts) != 4:
            continue
        if parts[0] not in BOJ_ROOT_NAMES:
            continue

        filename = parts[3]
        if filename == "README.md":
            continue

        # BaekjoonHub 는 "1000. A+B", 이 앱이 올린 폴더는 "1000번. 제목" 형태다 — 둘 다 받는다.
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
    url = f"https://raw.githubusercontent.com/{repository}/HEAD/{_encode_url_path(path)}"
    headers = {}
    if token:
        headers["Authorization"] = f"token {token}"
    response = requests.get(url, headers=headers, timeout=10)
    response.raise_for_status()
    return response.text
