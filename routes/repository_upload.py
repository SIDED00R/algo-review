"""풀이 저장소 업로드 — 저장 폴더, 커밋 메시지, 대상 저장소를 정해 GitHub 에 올린다.

가져오기는 기록을 저장하며 파일마다(save_and_push_submissions), 단건 등록은 한 커밋으로(push_review_bundle) 올린다.
"""

import logging

import requests
from fastapi import HTTPException

import clients as api_client
import db
from definitions.platforms import build_unsupported_platform_error
from routes.request_validation import require_problem_reference
from services.solution_readme import build_readme

logger = logging.getLogger("uvicorn.error")

# 경로 세그먼트 구분자만 바꾼다. `/` 가 제목에 있으면 폴더가 깊어져 재가져오기 파서의
# 4세그먼트 규약에서 빠진다. 나머지 특수문자는 clients.github._encode_url_path 가 인코딩한다.
_PATH_SEPARATORS = str.maketrans({"/": "-", "\\": "-"})


def save_and_push_submissions(platform: str, submissions: list[dict], repository: str, token: str) -> int:
    """가져온 제출을 저장하고, 저장소가 연결돼 있으면 코드가 있는 제출을 push 한다. push 성공 수를 돌려준다."""
    pushed_count = 0
    for submission in submissions:
        reference = submission["problem_reference"]
        db.save_solved_problem(
            # Codeforces 제출에는 problem_id 와 tier 가 없다.
            problem_id=submission.get("problem_id", 0),
            title=submission["title"],
            tier=submission.get("tier", 0),
            tier_name=submission["tier_name"],
            tags=submission["tags"],
            code=submission["code"],
            language=submission["language"],
            platform=platform,
            problem_reference=reference,
            solved_at=submission["solved_at"],
        )
        if not (repository and token and submission["code"]):
            continue
        extension = api_client.get_file_extension(submission["language"])
        folder, message = build_solution_target(platform, reference, submission["title"], submission["tier_name"])
        readme = build_readme(
            reference,
            submission["title"],
            submission["tier_name"],
            submission["tags"],
            submission["language"],
            submission["problem_url"],
            submitted_at=submission["solved_at"],
        )
        if _push_solution(repository, token, folder, reference, extension, submission["code"], readme, message):
            pushed_count += 1
    return pushed_count


def _push_solution(
    repository: str, token: str, folder: str, file_stem: str, extension: str, code: str, readme: str, message: str
) -> bool:
    """README + 코드 파일을 저장소에 push 하고 둘 다 성공했는지 돌려준다.

    저장소에 이 문제의 README 가 이미 있으면 아무것도 올리지 않고 False 다 — 가져오기의 README 에는
    문제 설명이 없어서, 덮으면 이미 올린 문제 설명과 리뷰가 지워진다.
    """
    if _has_readme(repository, token, folder):
        return False
    readme_ok = api_client.push_file_to_github(repository, token, f"{folder}/README.md", readme, message)
    code_ok = api_client.push_file_to_github(repository, token, f"{folder}/{file_stem}{extension}", code, message)
    if code_ok and not readme_ok:
        # 코드만 올라간 것은 반환값(False)으로 구별되지 않아 로그로 남긴다.
        logger.warning("README push 실패 (repo=%s, folder=%s) — 코드만 올라갔다", repository, folder)
    return code_ok and readme_ok


def _make_safe_path_segment(text: str) -> str:
    """문제 제목을 폴더명 한 세그먼트로 쓸 수 있게 만든다."""
    return " ".join(text.translate(_PATH_SEPARATORS).split()).strip(". ") or "제목 없음"


def build_solution_target(platform: str, problem_reference: str, title: str, tier_name: str = "") -> tuple[str, str]:
    """플랫폼별 저장소 폴더명과 커밋 메시지를 조립해 (folder, message) 반환."""
    name = _make_safe_path_segment(str(title))
    if platform == "boj":
        # `" "` 는 truthy 지만 split() 이 [] 라 그대로 인덱싱하면 IndexError 다.
        tier_category = _make_safe_path_segment((tier_name.split() or ["Unrated"])[0])
        folder = f"백준/{tier_category}/{problem_reference}번. {name}"
        message = f"[BOJ] {problem_reference}번. {name}"
    elif platform == "codeforces":
        folder = f"Codeforces/{problem_reference}. {name}"
        message = f"[Codeforces] {problem_reference}. {name}"
    elif platform == "leetcode":
        # tier_name 은 "LeetCode Easy" — 마지막 단어가 난이도 폴더가 된다.
        difficulty = _make_safe_path_segment((tier_name.split() or ["Unrated"])[-1])
        folder = f"LeetCode/{difficulty}/{problem_reference}. {name}"
        message = f"[LeetCode] {problem_reference}. {name}"
    else:
        raise build_unsupported_platform_error(platform)
    return folder, message


def merge_github_target(repository_override: str = "", token_override: str = "") -> tuple[str, str]:
    """직접 받은 저장소와 토큰을, 없으면 저장된 연결을 돌려준다. 둘 다 없으면 ("", "") 다.

    짝으로만 받는다 — 한쪽만 받으면 저장된 토큰(scope=repo)이 요청자가 고른 저장소에 커밋한다.
    """
    repository = (repository_override or "").strip()
    token = (token_override or "").strip()
    if repository or token:
        if not (repository and token):
            raise HTTPException(
                status_code=400,
                detail="저장소와 토큰은 함께 지정해야 합니다. 한쪽만 주면 저장된 연결 정보와 "
                "섞여 의도하지 않은 저장소에 커밋될 수 있습니다.",
            )
        return repository, token
    github_settings = db.get_github_settings()
    if not github_settings:
        return "", ""
    return github_settings["target_repository"], github_settings["access_token"]


def _has_readme(repository: str, token: str, folder: str) -> bool:
    """저장소에 이 문제의 README 가 이미 있는지 확인한다.

    조회 실패는 "있다" 로 본다 — 확실하지 않을 때 덮어쓰는 쪽으로 기울면 지켜야 할 문서를 지울 수 있다.
    """
    try:
        return api_client.get_github_file_sha(repository, f"{folder}/README.md", token) is not None
    except (requests.RequestException, ValueError, AttributeError) as e:
        logger.warning(
            "README 존재 확인 실패 (repo=%s, folder=%s) — 보수적으로 '있다'로 본다: %s", repository, folder, e
        )
        return True


def _scrape_statement_sections(
    repository: str, token: str, folder: str, platform: str, problem_reference: str
) -> tuple[str, str, str]:
    """플랫폼별 문제 본문을 스크래핑해 (문제 설명, 입력, 출력) 을 돌려준다."""
    if platform == "boj":
        sections = api_client.get_boj_problem_sections(int(problem_reference))
    elif platform == "codeforces":
        sections = api_client.get_codeforces_problem_sections(problem_reference)
    elif platform == "leetcode":
        sections = api_client.get_leetcode_problem_sections(problem_reference)
    else:
        raise build_unsupported_platform_error(platform)
    if not sections or not any(sections.values()):
        # 스크래핑 실패를 빈 섹션으로 오인하면 README 를 본문 없이 재생성해 기존 문제 설명을
        # 지운다. None 뿐 아니라 "200 인데 본문이 비었다" 도 실패로 본다.
        # 다만 지킬 문서가 없을 때는 막지 않는다 — 최초 등록이 이유 없이 차단된다.
        if _has_readme(repository, token, folder):
            raise HTTPException(
                status_code=502,
                detail="문제 본문을 불러오지 못해 기존 README 를 덮어쓰지 않았습니다. "
                "문제 설명을 직접 붙여 넣은 뒤 다시 올려주세요.",
            )
        sections = {}
    return sections.get("description", ""), sections.get("input", ""), sections.get("output", "")


def push_review_bundle(
    repository: str,
    token: str,
    *,
    platform: str,
    problem_reference: str,
    title: str,
    tier_name: str,
    tags: list,
    language: str,
    code: str,
    url: str = "",
    review: dict | None = None,
    description: str = "",
    input_description: str = "",
    output_description: str = "",
    submitted_at: str = "",
) -> str:
    """README 와 코드 파일을 한 커밋으로 올리고 폴더 경로를 돌려준다.

    본문 세 값이 모두 비면 문제 본문을 수집한다. description 에 `【문제】/【입력】/【출력】` 마커가 있으면
    build_readme 가 나눈다.

    Raises:
        HTTPException: 문제 번호 형식이 틀리면 400, 본문 수집이나 push 가 실패하면 502.
    """
    extension = api_client.get_file_extension(language)
    # 스크래핑 분기 밖에서 확인한다 — 안에 두면 본문을 함께 보낸 요청이 검증을 건너뛰어
    # `백준/Codeforces/abc번. …` 같은 경로가 저장소에 실제로 커밋된다.
    problem_reference = require_problem_reference(platform, problem_reference)
    url = url or api_client.get_problem_url(platform, problem_reference)
    folder, message = build_solution_target(platform, problem_reference, title, tier_name)

    # 호출자가 섹션을 하나라도 직접 줬으면 스크래핑하지 않는다. description 만 보고 분기하면
    # description="" + input_description/output_description 조합에서 호출자 값이 덮인다.
    if not (description or input_description or output_description):
        description, input_description, output_description = _scrape_statement_sections(
            repository, token, folder, platform, problem_reference
        )

    readme = build_readme(
        problem_reference,
        title,
        tier_name,
        tags,
        language,
        url,
        description,
        input_description,
        output_description,
        review,
        submitted_at,
    )
    files = [
        {"path": f"{folder}/README.md", "content": readme},
        {"path": f"{folder}/{problem_reference}{extension}", "content": code},
    ]
    if not api_client.push_files_to_github(repository, token, files, message):
        # push_files_to_github 는 네트워크 오류·401·404·422 를 전부 False 로 삼킨다.
        # 상류 실패로 본다.
        raise HTTPException(status_code=502, detail="GitHub push에 실패했습니다.")
    return folder


def require_github_target() -> tuple[str, str]:
    """연결된 저장소/토큰을 반환한다. 미연결·미선택이면 400 으로 안내한다."""
    github_repository, github_token = merge_github_target()
    if not github_token:
        raise HTTPException(status_code=400, detail="GitHub 연결이 필요합니다. 왼쪽 메뉴의 'GitHub 연결'을 눌러주세요.")
    if not github_repository:
        raise HTTPException(status_code=400, detail="GitHub 저장소를 선택해주세요.")
    return github_repository, github_token
