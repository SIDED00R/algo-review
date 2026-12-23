"""취약한 곳 — 리뷰의 '개선할 점'과, 추천이 쓰는 태그별 취약도."""

import json
from collections.abc import Callable

from sqlalchemy import select

from db.connection import open_session
from db.tables import Review, SolvedHistory
from db.tag_statistics import pick_first_judged_rows, tally_tag_efficiency


def get_weaknesses(platform: str) -> list[dict]:
    """판정이 있는 회차의 '개선할 점'을 최근 것부터 돌려준다. 없는 회차는 뺀다."""
    with open_session() as session:
        rows = session.execute(
            select(
                Review.platform,
                Review.problem_reference,
                Review.problem_id,
                Review.title,
                Review.tier_name,
                Review.weaknesses,
                Review.created_at,
            )
            .where(Review.platform == platform, Review.weaknesses.not_in(("[]", "null", "")))
            .order_by(Review.created_at.desc())
        ).mappings()
        return [{**row, "weaknesses": json.loads(row["weaknesses"])} for row in rows]


def get_tag_weakness_data(
    platform: str, min_tier: int | None = None, tag_key: Callable[[str], str] | None = None
) -> list:
    """추천이 쓰는 태그별 (푼 문제 수, 그중 tier >= min_tier 인 문제 수, 마지막 풀이일, poor 비율).

    문제 수는 리뷰와 가져온 기록의 합집합이다. poor 비율은 BOJ 는 문제당 첫 판정 행, 그 밖은 전 회차로 낸다.
    tag_key 를 주면 태그 이름을 그 값으로 바꿔 센다(한 행 안의 중복은 하나로). 결과의 tag 도 바꾼 값이다.
    """
    review_rows, solved_rows = _read_tag_rows(platform, tag_key)
    tag_data = _count_tag_solves(review_rows, solved_rows, min_tier)

    # tag_statistics 를 읽지 않고 위에서 읽어온 행으로 센다 — 그 표의 재계산은 get_tag_statistics() 만
    # 트리거하므로 추천 경로에서는 낡은 값이 남는다.
    counted = pick_first_judged_rows(review_rows) if platform == "boj" else review_rows
    poor_ratio_by_tag = {
        tag: counts["poor_count"] / counts["total_count"]
        for tag, counts in tally_tag_efficiency(counted).items()
        if counts["total_count"] > 0
    }

    return [
        {
            "tag": tag,
            "solve_count": data["count"],
            "near_count": data["near"],
            "last_solved_at": data["last_date"],
            "poor_ratio": poor_ratio_by_tag.get(tag, 0.0),
        }
        for tag, data in tag_data.items()
    ]


def _read_tag_rows(platform: str, tag_key: Callable[[str], str] | None) -> tuple[list[dict], list[dict]]:
    """(리뷰 행, 가져온 기록 행). tags 는 파싱해 두고, tag_key 가 있으면 그 값으로 바꾼다."""
    with open_session() as session:
        review_statement = (
            select(Review.problem_reference, Review.tags, Review.efficiency, Review.created_at, Review.tier)
            .where(Review.platform == platform)
            .order_by(Review.created_at.asc())
        )  # pick_first_judged_rows 가 순서를 요구한다
        solved_statement = select(
            SolvedHistory.problem_reference, SolvedHistory.tags, SolvedHistory.imported_at, SolvedHistory.tier
        ).where(SolvedHistory.platform == platform)
        review_rows = [dict(row) for row in session.execute(review_statement).mappings().all()]
        solved_rows = [dict(row) for row in session.execute(solved_statement).mappings().all()]

    for row in review_rows + solved_rows:
        tags = json.loads(row["tags"])
        row["tags"] = list(dict.fromkeys(map(tag_key, tags))) if tag_key else tags
    return review_rows, solved_rows


def _count_tag_solves(review_rows: list[dict], solved_rows: list[dict], min_tier: int | None) -> dict:
    """태그 → {"count": 푼 문제 수, "near": 수준 근처 문제 수, "last_date": 마지막 풀이일}."""
    # solve_count 는 문제 수다 — 회차를 세면 재제출이 많은 태그일수록 덜 취약해 보인다.
    # near 는 쉬운 문제를 많이 푼 태그가 지금 수준에서도 강한 태그로 보이지 않게 한다.
    tag_data = {}
    seen_references: dict[str, set] = {}
    near_references: dict[str, set] = {}

    def _tally(tags, reference, date, tier):
        for tag in tags:
            if tag not in tag_data:
                tag_data[tag] = {"count": 0, "near": 0, "last_date": ""}
                seen_references[tag] = set()
                near_references[tag] = set()
            if reference not in seen_references[tag]:
                seen_references[tag].add(reference)
                tag_data[tag]["count"] += 1
            if (min_tier is None or tier >= min_tier) and reference not in near_references[tag]:
                near_references[tag].add(reference)
                tag_data[tag]["near"] += 1
            if date > tag_data[tag]["last_date"]:
                tag_data[tag]["last_date"] = date

    for row in review_rows:
        _tally(row["tags"], row["problem_reference"], row.get("created_at", ""), row["tier"])
    for row in solved_rows:
        _tally(row["tags"], row["problem_reference"], row.get("imported_at", ""), row["tier"])
    return tag_data
