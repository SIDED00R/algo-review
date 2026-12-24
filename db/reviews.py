"""리뷰 회차의 저장·갱신과 회차 단위 조회."""

import json

from sqlalchemy import delete, func, select, update

from db.connection import open_session
from db.normalize import normalize_common_row
from db.tables import Review, SavedProblem
from db.tag_statistics import bump_tag_statistics
from definitions.review_efficiency import PENDING_EFFICIENCY
from timestamps import get_utc_now_iso


def save_review(
    problem_id: int,
    title: str,
    tier: int,
    tags: list,
    code: str,
    feedback: str,
    efficiency: str,
    complexity: str = "",
    space_complexity: str = "",
    better_algorithm: str = "",
    strengths: list | None = None,
    weaknesses: list | None = None,
    platform: str = "boj",
    problem_reference: str | None = None,
    tier_name: str = "",
    language: str = "",
    problem_statement: str = "",
    solve_seconds: int = 0,
    solved_at: str = "",
) -> int:
    """제출 회차 하나를 쌓고 그 id 를 돌려준다. 이 문제를 '나중에 풀기'에 담아 뒀으면 함께 뺀다."""
    tags = tags or []
    review = Review(
        problem_id=problem_id,
        platform=(platform or "boj").strip().lower(),
        problem_reference=(problem_reference or str(problem_id)).strip(),
        title=title,
        tier=tier,
        tier_name=tier_name,
        # NOT NULL 컬럼은 `or ""` — 호출부의 None 이 IntegrityError 가 된다.
        tags=json.dumps(tags, ensure_ascii=False),
        code=code,
        feedback=feedback or "",
        efficiency=efficiency,
        complexity=complexity or "",
        space_complexity=space_complexity or "",
        better_algorithm=better_algorithm or "",
        strengths=json.dumps(strengths or [], ensure_ascii=False),
        weaknesses=json.dumps(weaknesses or [], ensure_ascii=False),
        language=language or "",
        problem_statement=problem_statement or "",
        solve_seconds=solve_seconds,
        solved_at=solved_at or "",
        created_at=get_utc_now_iso(),
    )
    with open_session(commit=True) as session:
        _insert_review(session, review, tags)
    return review.id


def _insert_review(session, review: Review, tags: list) -> None:
    """회차를 넣고, 그 문제를 '나중에 풀기'에서 빼고, 첫 판정이면 태그 통계를 센다."""
    platform, problem_reference = review.platform, review.problem_reference
    # 대기 행은 첫 제출 판정에서 뺀다(update_pending_review 의 기준과 같아야 한다).
    is_first_submission = _count_judged_reviews(session, platform, problem_reference) == 0

    session.add(review)
    session.execute(
        delete(SavedProblem).where(
            SavedProblem.platform == platform, SavedProblem.problem_reference == problem_reference
        )
    )

    # tag_statistics 는 BOJ 첫 제출에서만, 판정이 있는 행만 집계한다.
    if is_first_submission and platform == "boj" and review.efficiency != PENDING_EFFICIENCY:
        bump_tag_statistics(session, tags, review.efficiency)


def _count_judged_reviews(session, platform: str, problem_reference: str) -> int:
    """그 문제의 판정이 있는(대기 행이 아닌) 리뷰 수."""
    return session.scalar(
        select(func.count())
        .select_from(Review)
        .where(
            Review.platform == platform,
            Review.problem_reference == problem_reference,
            Review.efficiency != PENDING_EFFICIENCY,
        )
    )


def update_pending_review(platform: str, problem_reference: str, result: dict, *, review_id: int) -> bool:
    """`review_id` 회차를 리뷰 결과로 채운다. 그 행이 대기 상태가 아니면 False.

    대상은 호출부가 지정한다 — 여기서 "최신 대기 행" 을 찾으면 다른 회차에 결과가 붙는다.
    행을 새로 쌓지 않으므로 제출 회차는 늘지 않는다. 이 문제의 첫 리뷰면 tag_statistics 도 센다.
    """
    platform = (platform or "boj").strip().lower()
    problem_reference = (problem_reference or "").strip()

    efficiency = result["efficiency"]
    with open_session(commit=True) as session:
        # UPDATE 보다 먼저 센다 — 뒤면 방금 채운 자기 행이 포함된다.
        judged_review_count = _count_judged_reviews(session, platform, problem_reference)

        claimed = session.execute(
            update(Review)
            .where(
                Review.id == review_id,
                Review.platform == platform,
                Review.problem_reference == problem_reference,
                # 선점 조건 — 동시 요청 중 한쪽만 rowcount 1 을 받는다.
                Review.efficiency == PENDING_EFFICIENCY,
            )
            .values(
                efficiency=efficiency,
                # `.get(k, default)` 대신 `or ""` — 값이 null 이면 default 가 적용되지 않는다.
                complexity=result.get("complexity") or "",
                space_complexity=result.get("space_complexity") or "",
                better_algorithm=result.get("better_algorithm") or "",
                feedback=result.get("feedback") or "",
                # 리스트도 `or []` 로 통일한다 — json.dumps(None) 은 IntegrityError 없이
                # 문자열 "null" 을 만들어 통과하고, 읽을 때 None 이 되어 API 가 null 을 내보낸다.
                strengths=json.dumps(result.get("strengths") or [], ensure_ascii=False),
                weaknesses=json.dumps(result.get("weaknesses") or [], ensure_ascii=False),
            )
        ).rowcount
        if not claimed:
            return False

        if platform == "boj" and judged_review_count == 0:
            tags = session.scalar(select(Review.tags).where(Review.id == review_id))
            bump_tag_statistics(session, json.loads(tags), efficiency)
        return True


def refresh_unresolved_problem_metadata(problem_id: int, information: dict) -> int:
    """자리표시 메타로 저장된 BOJ 행을 실제 문제 메타로 갱신하고 갱신한 행 수를 돌려준다.

    자리표시 행은 제목이 "문제 {번호}", 티어 0, 태그 없음이다(solved.ac 장애 중 저장).
    제목·티어·태그만 갱신한다 — 코드·판정·피드백은 제출의 속성이라 건드리지 않는다.
    """
    placeholder = f"문제 {problem_id}"
    tags_json = json.dumps(information.get("tags") or [], ensure_ascii=False)
    with open_session(commit=True) as session:
        return session.execute(
            update(Review)
            .where(
                Review.platform == "boj", Review.problem_id == problem_id, Review.title == placeholder, Review.tier == 0
            )
            .values(
                title=information["title"],
                tier=information["tier"],
                tier_name=information.get("tier_name") or "",
                tags=tags_json,
            )
        ).rowcount


def get_stored_problem_statement(platform: str, problem_reference: str) -> str:
    """그 문제의 회차 중 비어 있지 않은 가장 최근 본문.

    problem_statement 는 회차마다 저장되지만 의미는 문제의 속성이다.
    """
    platform = (platform or "boj").strip().lower()
    with open_session() as session:
        return (
            session.scalar(
                select(Review.problem_statement)
                .where(
                    Review.platform == platform,
                    Review.problem_reference == str(problem_reference).strip(),
                    Review.problem_statement != "",
                )
                .order_by(Review.created_at.desc())
                .limit(1)
            )
            or ""
        )


def get_review_history(limit: int = 10, platform: str | None = None) -> list:
    """판정이 있는 리뷰를 최근 것부터 limit 개. 리뷰 대기 회차는 빼고, 코드와 피드백은 싣지 않는다."""
    with open_session() as session:
        select_statement = select(
            Review.id,
            Review.problem_id,
            Review.platform,
            Review.problem_reference,
            Review.title,
            Review.tier,
            Review.tier_name,
            Review.tags,
            Review.efficiency,
            Review.created_at,
        ).where(Review.efficiency != PENDING_EFFICIENCY)
        if platform:
            select_statement = select_statement.where(Review.platform == platform.strip().lower())
        select_statement = select_statement.order_by(Review.created_at.desc()).limit(limit)
        rows = session.execute(select_statement).mappings().all()
    result = [dict(row) for row in rows]
    for row in result:
        normalize_common_row(row)
    return result
