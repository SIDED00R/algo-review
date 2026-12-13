"""solved.ac 일시 장애 중 저장된 자리표시 메타(제목 "문제 N", 티어 0, 태그 없음)가 굳지 않는지.

`db.get_cached_problem_info` 는 가장 최근 리뷰 행을 캐시로 쓴다 — 자리표시를 캐시로 인정하면 solved.ac 가
복구돼도 다시 조회하지 않고, 그 문제는 태그 통계·평균 티어에서 계속 빠진다.
"""

from unittest.mock import patch

import requests

import clients
import db
from routes.problem_resolve import resolve_problem_info

_REAL = {
    "id": 1000,
    "platform": "boj",
    "problem_ref": "1000",
    "title": "A+B",
    "tier": 1,
    "tier_name": "Bronze V",
    "tags": ["구현", "사칙연산"],
}


def _save(info, efficiency="poor"):
    db.save_review(
        info["id"],
        info["title"],
        info["tier"],
        info["tags"],
        "print(1)",
        "fb",
        efficiency,
        platform="boj",
        problem_ref=info["problem_ref"],
        tier_name=info["tier_name"],
        language="Python 3",
    )


def _resolve_while_solved_ac_down():
    with patch.object(clients, "get_problem_info", side_effect=requests.HTTPError("503")):
        return resolve_problem_info("boj", 1000, None)


def _resolve_while_solved_ac_up():
    with patch.object(clients, "get_problem_info", return_value=dict(_REAL)):
        return resolve_problem_info("boj", 1000, None)


def test_resolve_problem_info_placeholder_saved_during_outage_refetched_after_recovery():
    _save(_resolve_while_solved_ac_down())

    healed = _resolve_while_solved_ac_up()

    assert (healed["title"], healed["tier"], healed["tags"]) == ("A+B", 1, ["구현", "사칙연산"])


def test_resolve_problem_info_after_recovery_repairs_saved_row_metadata_only():
    """제목·티어·태그는 문제의 속성이라 고치지만, 제출 코드·판정은 제출의 속성이라 건드리지 않는다."""
    _save(_resolve_while_solved_ac_down(), efficiency="good")

    _resolve_while_solved_ac_up()

    rows = db.get_reviews_by_problem("boj", "1000")
    assert len(rows) == 1
    assert (rows[0]["title"], rows[0]["tier"], rows[0]["tags"]) == ("A+B", 1, ["구현", "사칙연산"])
    assert (rows[0]["efficiency"], rows[0]["code"]) == ("good", "print(1)")
