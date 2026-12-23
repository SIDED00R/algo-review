"""db.solved 의 덮어쓰기 규칙."""

import db


def save_solved(**overrides):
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
    save_solved(problem_id=1, problem_reference="1", title="첫 제목")
    save_solved(problem_id=1, problem_reference="1", title="둘째 제목")
    history = db.get_solved_history()["problems"]
    assert len(history) == 1
    assert history[0]["title"] == "첫 제목"


def test_fill_missing_solved_values_fills_only_empty_columns():
    """다시 가져온 값으로 덮으면 먼저 가져온 코드가 최근 제출로 바뀐다."""
    save_solved(platform="codeforces", problem_reference="1A", code="원래 코드", language="Python 3")
    save_solved(platform="codeforces", problem_reference="2A", solved_at="2026-01-01T00:00:00+00:00")
    fetched = {"code": "새 코드", "language": "C++", "solved_at": "2026-05-05T00:00:00+00:00"}

    submissions = [{"problem_reference": reference, **fetched} for reference in ("1A", "2A")]
    db.fill_missing_solved_values("codeforces", submissions)

    first, second = (db.claim_solved_problem("codeforces", reference) for reference in ("1A", "2A"))
    assert (first["code"], first["language"], first["solved_at"]) == ("원래 코드", "Python 3", fetched["solved_at"])
    assert (second["code"], second["language"], second["solved_at"]) == ("새 코드", "C++", "2026-01-01T00:00:00+00:00")
