"""풀이 저장소 업로드 — GitHub push(README 조립, 저장 폴더·커밋 메시지, 저장소 타깃 병합, 번들 push).

push_solution 은 파일별 PUT 이다(가져오기처럼 수백 건을 훑는 경로에서 한 문제가 실패해도
나머지가 진행된다). push_review_bundle 은 README+코드를 한 커밋으로 묶는다(단건 등록은
저장소 이력이 문제 단위로 남는다).
"""

import logging
import re
from datetime import UTC, datetime, timedelta, timezone

import requests
from fastapi import HTTPException

import clients as api_client
import db
from markdown_escape import escape_single_tildes
from platforms import build_unsupported_platform_error
from review_efficiency import EFFICIENCY_LABELS
from routes.request_validation import require_problem_reference

logger = logging.getLogger("uvicorn.error")

KST = timezone(timedelta(hours=9))


def push_solution(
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
        # README 만 실패하면 호출부가 성공으로 집계해 사용자에게 보고되는 숫자가 틀린다.
        logger.warning("README push 실패 (repo=%s, folder=%s) — 코드만 올라갔다", repository, folder)
    return code_ok and readme_ok


# 경로 세그먼트 구분자만 바꾼다. `/` 가 제목에 있으면 폴더가 깊어져 재가져오기 파서의
# 4세그먼트 규약에서 빠진다. 나머지 특수문자는 clients.github._encode_url_path 가 인코딩한다.
_PATH_SEPARATORS = str.maketrans({"/": "-", "\\": "-"})


def make_safe_path_segment(text: str) -> str:
    """문제 제목을 폴더명 한 세그먼트로 쓸 수 있게 만든다."""
    return " ".join(text.translate(_PATH_SEPARATORS).split()).strip(". ") or "제목 없음"


def build_solution_target(
    platform: str, problem_reference: str | int, title: str, tier_name: str = ""
) -> tuple[str, str]:
    """플랫폼별 저장소 폴더명과 커밋 메시지를 조립해 (folder, message) 반환."""
    name = make_safe_path_segment(str(title))
    if platform == "boj":
        # `" "` 는 truthy 지만 split() 이 [] 라 그대로 인덱싱하면 IndexError 다.
        tier_category = make_safe_path_segment((tier_name.split() or ["Unrated"])[0])
        folder = f"백준/{tier_category}/{problem_reference}번. {name}"
        message = f"[BOJ] {problem_reference}번. {name}"
    elif platform == "codeforces":
        folder = f"Codeforces/{problem_reference}. {name}"
        message = f"[Codeforces] {problem_reference}. {name}"
    elif platform == "leetcode":
        # tier_name 은 "LeetCode Easy" — 마지막 단어가 난이도 폴더가 된다.
        difficulty = make_safe_path_segment((tier_name.split() or ["Unrated"])[-1])
        folder = f"LeetCode/{difficulty}/{problem_reference}. {name}"
        message = f"[LeetCode] {problem_reference}. {name}"
    else:
        raise build_unsupported_platform_error(platform)
    return folder, message


def merge_github_target(repository_override: str = "", token_override: str = "") -> tuple[str, str]:
    """override 우선으로 GitHub 저장소/토큰을 병합, 둘 다 없으면 ("", "") 반환.

    저장소와 토큰은 **짝으로만** 받는다. 한쪽만 override 하면 나머지가 저장된 값으로
    폴백해, 요청자가 고른 저장소에 저장된 토큰으로 커밋하게 된다 — `scope=repo` 토큰이라
    그 계정이 쓰기 권한을 가진 모든 저장소가 대상이 된다.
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


def _build_review_section_lines(review: dict) -> list[str]:
    """README 의 '## 코드 리뷰' 섹션 줄 목록. 리뷰 대기 행이면 안내 한 줄만 넣는다."""
    lines = ["", "## 코드 리뷰", ""]
    if review.get("efficiency") == db.PENDING_EFFICIENCY:
        return lines + ["⏳ AI 리뷰 대기 중 — 앱에서 리뷰를 실행하면 이 문서가 갱신됩니다."]

    # 리뷰 텍스트는 GitHub 가 GFM 으로 그린다 — `1~2, 3~4` 가 취소선이 되지 않게 이스케이프한다.
    lines.append(f"- 효율성: {EFFICIENCY_LABELS.get(review.get('efficiency'), '-')}")
    if review.get("complexity"):
        lines.append(f"- 시간복잡도: {escape_single_tildes(review['complexity'])}")
    if review.get("space_complexity"):
        lines.append(f"- 공간복잡도: {escape_single_tildes(review['space_complexity'])}")
    if review.get("better_algorithm"):
        lines.append(f"- 더 나은 알고리즘: {escape_single_tildes(review['better_algorithm'])}")
    for label, key in (("잘한 점", "strengths"), ("개선할 점", "weaknesses")):
        items = review.get(key) or []
        if items:
            lines += ["", f"### {label}", ""] + [f"- {escape_single_tildes(str(item))}" for item in items]
    if review.get("feedback"):
        lines += ["", "### 상세 피드백", "", escape_single_tildes(review["feedback"])]
    return lines


def _has_readme(repository: str, token: str, folder: str) -> bool:
    """저장소에 이 문제의 README 가 이미 있는지. 조회 실패는 "있다" 로 본다 —
    확실하지 않을 때 덮어쓰는 쪽으로 기울면 지켜야 할 문서를 지울 수 있다."""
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
        # 지킬 기존 문서가 없다 — 본문 없이 진행한다.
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
    """README + 코드 파일을 저장소에 push 하고 폴더 경로를 반환한다. 실패 시 HTTPException(400: 문제 번호 형식, 502: 본문 수집·push 실패).

    description 이 비어 있으면 플랫폼별 문제 본문을 스크래핑한다. 스크래핑이 실패하면 저장소에
    그 README 가 실제로 있을 때만 502 로 막는다(지킬 문서가 없으면 최초 등록이 차단된다).

    description 을 직접 주면 input/output 은 호출자 책임이다. `【문제】/【입력】/【출력】`
    마커가 있으면 build_readme 가 세 섹션으로 되쪼갠다.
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
        raise HTTPException(
            status_code=400, detail="GitHub 연결이 필요합니다. 헤더의 '🐙 GitHub 연결' 버튼을 눌러주세요."
        )
    if not github_repository:
        raise HTTPException(status_code=400, detail="GitHub 저장소를 선택해주세요.")
    return github_repository, github_token


def _format_submitted_at(submitted_at: str) -> str:
    """'제출 일자' 표기. 재업로드는 원래 제출 시각을 그대로 써야 앱 기록과 어긋나지 않는다."""
    if submitted_at:
        try:
            return _format_kst(datetime.fromisoformat(submitted_at))
        except ValueError:
            logger.warning("제출 시각을 읽지 못해 지금 시각을 적는다: %r", submitted_at)
    return _format_kst(datetime.now(KST))


def _format_kst(moment: datetime) -> str:
    """KST 로 변환해 표기한다. tz 가 없는 값은 UTC 로 간주한다(timestamps.parse_stored 와
    같은 규칙) — 오프셋 없이 저장된 옛 행은 전부 Cloud Run(UTC)이 쓴 것이다."""
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    moment = moment.astimezone(KST)
    return f"{moment.year}년 {moment.month}월 {moment.day}일 {moment.strftime('%H:%M:%S')}"


# 백필이 만든 본문은 세 섹션을 이 마커로 묶은 한 덩어리다
# (backfill_statements.parse_readme_sections 참조).
_STATEMENT_MARKERS = re.compile(r"【(문제|입력|출력)】\s*")


def split_statement_markers(description: str) -> tuple[str, str, str]:
    """`【문제】…【입력】…【출력】` 한 덩어리를 (문제, 입력, 출력) 으로 되쪼갠다.

    마커가 없으면 전체를 문제 설명으로 본다. 재푸시 경로는 저장된 problem_statement
    하나만 갖고 있어서, 쪼개지 않으면 README 의 `## 입력`·`## 출력` 섹션이 사라진다.
    """
    if not description or "【" not in description:
        return description, "", ""
    parts = _STATEMENT_MARKERS.split(description)
    # parts = [머리말, 라벨1, 본문1, 라벨2, 본문2, ...]
    found = {}
    for i in range(1, len(parts) - 1, 2):
        found[parts[i]] = parts[i + 1].strip()
    if not found:
        return description, "", ""
    return found.get("문제", parts[0].strip()), found.get("입력", ""), found.get("출력", "")


def build_readme(
    problem_reference: str,
    title: str,
    tier_name: str,
    tags: list,
    language: str,
    url: str,
    description: str = "",
    input_description: str = "",
    output_description: str = "",
    review: dict | None = None,
    submitted_at: str = "",
) -> str:
    # 호출자가 입력/출력을 따로 주지 않았고 본문에 마커가 있으면 되쪼갠다.
    if description and not (input_description or output_description):
        description, input_description, output_description = split_statement_markers(description)
    submitted_date = _format_submitted_at(submitted_at)
    tags_text = ", ".join(f"`{tag}`" for tag in tags) if tags else "없음"

    lines = [
        f"# [{tier_name}] {title} - {problem_reference}",
        "",
        f"[문제 링크]({url})",
        "",
        "## 성능 요약",
        "",
        "메모리: - KB, 시간: - ms",
        "",
        "## 분류",
        "",
        tags_text,
        "",
        "## 제출 일자",
        "",
        submitted_date,
    ]
    # CF 본문에는 수식 이미지 마커가 섞여 있다 — 저장소에 그대로 커밋되지 않도록
    # 마크다운 이미지로 바꾼다. 마커가 없는 BOJ 본문에는 아무 영향이 없다.
    if description:
        lines += ["", "## 문제 설명", "", api_client.convert_tex_markers_to_markdown(description)]
    if input_description:
        lines += ["", "## 입력", "", api_client.convert_tex_markers_to_markdown(input_description)]
    if output_description:
        lines += ["", "## 출력", "", api_client.convert_tex_markers_to_markdown(output_description)]
    if review is not None:
        lines += _build_review_section_lines(review)
    return "\n".join(lines) + "\n"
