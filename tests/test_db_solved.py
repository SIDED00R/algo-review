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


def test_claim_solved_problem_restored_row_keeps_imported_at():
    """리뷰가 실패하면 라우터가 선점한 행을 같은 값으로 되돌린다.

    가져온 시각이 오늘로 바뀌면 목록 순서가 뒤집힌다.
    """
    save_solved(problem_id=1000, problem_reference="1000", imported_at="2026-01-01T00:00:00+00:00")
    save_solved(problem_id=2000, problem_reference="2000", imported_at="2026-06-01T00:00:00+00:00")

    claimed = db.claim_solved_problem("boj", "1000")
    db.save_solved_problem(
        claimed["problem_id"],
        claimed["title"],
        claimed["tier"],
        claimed["tags"],
        code=claimed["code"],
        language=claimed["language"],
        platform="boj",
        problem_reference="1000",
        tier_name=claimed["tier_name"],
        imported_at=claimed["imported_at"],
    )

    history = db.get_solved_history()["problems"]
    assert history[1]["problem_reference"] == "1000"
    assert history[1]["imported_at"] == "2026-01-01T00:00:00+00:00"
