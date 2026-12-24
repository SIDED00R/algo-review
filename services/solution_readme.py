"""풀이 저장소에 올리는 문제별 README 본문."""

import logging
import re
from datetime import UTC, datetime, timedelta, timezone

import clients as api_client
from definitions.review_efficiency import EFFICIENCY_LABELS, PENDING_EFFICIENCY
from services.markdown_escape import escape_single_tildes

logger = logging.getLogger("uvicorn.error")

_KST = timezone(timedelta(hours=9))
# 저장된 백준 본문에는 세 섹션을 이 마커로 묶은 한 덩어리가 있다(백필로 채운 본문).
# 나머지는 사용자가 붙여 넣은 원문이다.
_STATEMENT_MARKERS = re.compile(r"【(문제|입력|출력)】\s*")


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
    """문제 README 본문을 만든다. 입력·출력 없이 description 에 마커가 있으면 절로 나누고, review 를 주면 리뷰 절을 붙인다."""
    if description and not (input_description or output_description):
        description, input_description, output_description = _split_statement_markers(description)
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


def _split_statement_markers(description: str) -> tuple[str, str, str]:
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


def _format_submitted_at(submitted_at: str) -> str:
    """'제출 일자' 표기. 재업로드는 원래 제출 시각을 그대로 써야 앱 기록과 어긋나지 않는다."""
    if submitted_at:
        try:
            return _format_kst(datetime.fromisoformat(submitted_at))
        except ValueError:
            logger.warning("제출 시각을 읽지 못해 지금 시각을 적는다: %r", submitted_at)
    return _format_kst(datetime.now(_KST))


def _format_kst(moment: datetime) -> str:
    """KST 로 변환해 표기한다.

    tz 가 없는 값은 UTC 로 본다(timestamps.parse_stored 와 같은 규칙).
    """
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=UTC)
    moment = moment.astimezone(_KST)
    return f"{moment.year}년 {moment.month}월 {moment.day}일 {moment.strftime('%H:%M:%S')}"


def _build_review_section_lines(review: dict) -> list[str]:
    """README 의 '## 코드 리뷰' 섹션 줄 목록. 리뷰 대기 행이면 안내 한 줄만 넣는다."""
    lines = ["", "## 코드 리뷰", ""]
    if review.get("efficiency") == PENDING_EFFICIENCY:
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
