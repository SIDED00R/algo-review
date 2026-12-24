"""db.solved_history 의 덮어쓰기 규칙."""

import db


def _save_solved(**overrides):
    arguments = {
        "problem_id": 1000,
        "title": "풀이 문제",
        "tier": 10,
        "tags": ["dp"],
        "code": "",
        "language": "",
        "platform": "boj",
        "problem_reference": None,
        "tier_name": "",
    }
    arguments.update(overrides)
    db.save_solved_problem(**arguments)


def test_save_solved_problem_existing_key_keeps_first_row():
    _save_solved(problem_id=1, problem_reference="1", title="첫 제목")
    _save_solved(problem_id=1, problem_reference="1", title="둘째 제목")
    history = db.get_solved_history()["problems"]
    assert len(history) == 1
    assert history[0]["title"] == "첫 제목"


def test_fill_missing_solved_values_fills_only_empty_columns():
    """다시 가져온 값으로 덮으면 먼저 가져온 코드가 최근 제출로 바뀐다."""
    _save_solved(platform="codeforces", problem_reference="1A", code="원래 코드", language="Python 3")
    _save_solved(platform="codeforces", problem_reference="2A", solved_at="2026-01-01T00:00:00+00:00")
    submissions = [
        {
            "problem_reference": "1A",
            "code": "새 코드",
            "language": "C++",
            "solved_at": "2026-05-05T00:00:00+00:00",
        },
        {
            "problem_reference": "2A",
            "code": "새 코드",
            "language": "C++",
            "solved_at": "2026-05-05T00:00:00+00:00",
        },
    ]

    db.fill_missing_solved_values("codeforces", submissions)

    first = db.claim_solved_problem("codeforces", "1A")
    second = db.claim_solved_problem("codeforces", "2A")
    assert (first["code"], first["language"], first["solved_at"]) == (
        "원래 코드",
        "Python 3",
        "2026-05-05T00:00:00+00:00",
    )
    assert (second["code"], second["language"], second["solved_at"]) == ("새 코드", "C++", "2026-01-01T00:00:00+00:00")
