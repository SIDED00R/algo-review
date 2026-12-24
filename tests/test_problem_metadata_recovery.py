"""solved.ac 일시 장애 중 저장된 자리표시 메타(제목 "문제 N", 티어 0, 태그 없음)가 굳지 않는지."""

from unittest.mock import patch

import requests

import clients
import db
from routes.problem_resolve import resolve_problem_information

_REAL = {
    "id": 1000,
    "platform": "boj",
    "problem_reference": "1000",
    "title": "A+B",
    "tier": 1,
    "tier_name": "Bronze V",
    "tags": ["구현", "사칙연산"],
}


def _save(information, efficiency="poor"):
    db.save_review(
        information["id"],
        information["title"],
        information["tier"],
        information["tags"],
        "print(1)",
        "fb",
        efficiency,
        platform="boj",
        problem_reference=information["problem_reference"],
        tier_name=information["tier_name"],
        language="Python 3",
    )


def _resolve_while_solved_ac_down():
    with patch.object(clients, "get_boj_problem_information", side_effect=requests.HTTPError("503")):
        return resolve_problem_information("boj", 1000, None)


def _resolve_while_solved_ac_up():
    with patch.object(clients, "get_boj_problem_information", return_value=dict(_REAL)):
        return resolve_problem_information("boj", 1000, None)


def test_resolve_problem_information_placeholder_saved_during_outage_refetched_after_recovery():
    _save(_resolve_while_solved_ac_down())

    healed = _resolve_while_solved_ac_up()

    assert (healed["title"], healed["tier"], healed["tags"]) == ("A+B", 1, ["구현", "사칙연산"])


def test_resolve_problem_information_after_recovery_repairs_saved_row_metadata_only():
    _save(_resolve_while_solved_ac_down(), efficiency="good")

    _resolve_while_solved_ac_up()

    rows = db.get_reviews_by_problem("boj", "1000")
    assert len(rows) == 1
    assert (rows[0]["title"], rows[0]["tier"], rows[0]["tags"]) == ("A+B", 1, ["구현", "사칙연산"])
    assert (rows[0]["efficiency"], rows[0]["code"]) == ("good", "print(1)")
