"""언어별 풀이 API — 언어마다 하나인 풀이의 덮어쓰기와, 저장소에 올리는 파일.

GitHub 는 커밋 함수를 대역으로 끊는다.
"""

import pytest

import clients
import db
from routes import language_solutions

_URL = "/api/language-solutions/boj/1260"


@pytest.fixture
def minimal_client(minimal_application):
    return minimal_application(language_solutions.router)


def _save_python_review():
    db.save_review(
        problem_id=1260,
        title="DFS와 BFS",
        tier=9,
        tags=["그래프 이론"],
        code="print(1)",
        feedback="",
        efficiency="good",
        problem_reference="1260",
        tier_name="Silver II",
        language="Python 3",
    )


def _capture_pushed_files(monkeypatch) -> list:
    """GitHub 커밋 대역 — 커밋마다 올린 파일 목록을 담는다. 저장소는 저장된 연결 정보로 정한다."""
    db.save_github_settings("token", "me", "me/solutions")
    pushed = []
    monkeypatch.setattr(
        clients, "push_files_to_github", lambda repository, token, files, message: pushed.append(files) or True
    )
    return pushed


def test_save_language_solution_other_language_keeps_existing_solution(minimal_client):
    minimal_client.post(_URL, json={"language": "cpp", "code": "int main() {}"})

    minimal_client.post(_URL, json={"language": "python3", "code": "print(2)"})

    assert db.get_language_solution("boj", "1260", "cpp")["code"] == "int main() {}"
    assert db.get_language_solution("boj", "1260", "python3")["code"] == "print(2)"


def test_save_language_solution_same_language_overwrites_code_and_keeps_created_at(minimal_client, at_time):
    at_time("2026-12-01T00:00:00")
    minimal_client.post(_URL, json={"language": "cpp", "code": "int main() { return 1; }"})
    at_time("2026-12-19T05:20:00")

    minimal_client.post(_URL, json={"language": "cpp", "code": "int main() { return 2; }"})

    solution = db.get_language_solution("boj", "1260", "cpp")
    assert (solution["code"], solution["created_at"], solution["updated_at"]) == (
        "int main() { return 2; }",
        "2026-12-01T00:00:00+00:00",
        "2026-12-19T05:20:00+00:00",
    )


def test_save_language_solution_blank_code_returns_400_and_keeps_saved_code(minimal_client):
    """빈 코드로 덮으면 저장해 둔 풀이가 사라진다."""
    minimal_client.post(_URL, json={"language": "cpp", "code": "int main() {}"})

    response = minimal_client.post(_URL, json={"language": "cpp", "code": "  \n"})

    assert response.status_code == 400
    assert db.get_language_solution("boj", "1260", "cpp")["code"] == "int main() {}"


def test_push_language_solution_commits_only_code_file_in_review_folder(minimal_client, monkeypatch):
    """README 를 다시 만들면 올라가 있던 문제 설명과 리뷰가 바뀐다 — 리뷰를 올린 폴더에 코드 파일 하나만 올린다."""
    _save_python_review()
    db.save_language_solution("boj", "1260", "cpp", "int main() {}")
    pushed = _capture_pushed_files(monkeypatch)

    response = minimal_client.post(f"{_URL}/cpp/push")

    assert response.status_code == 200
    assert pushed == [[{"path": "백준/Silver/1260번. DFS와 BFS/1260.cpp", "content": "int main() {}"}]]


def test_push_language_solution_same_extension_as_review_returns_409_without_push(minimal_client, monkeypatch):
    """원래 풀이와 확장자가 같으면 경로가 같아 리뷰한 코드를 덮는다."""
    _save_python_review()
    db.save_language_solution("boj", "1260", "python3", "print(2)")
    pushed = _capture_pushed_files(monkeypatch)

    response = minimal_client.post(f"{_URL}/python3/push")

    assert response.status_code == 409
    assert pushed == []


def test_push_language_solution_older_round_extension_returns_409_without_push(minimal_client, monkeypatch, at_time):
    """옛 회차에 올린 리뷰 코드 파일도 저장소에 남아 있다 — 최신 회차와 언어가 달라도 덮지 않는다."""
    at_time("2026-12-01T00:00:00")
    _save_python_review()
    at_time("2026-12-10T00:00:00")
    db.save_review(
        problem_id=1260,
        title="DFS와 BFS",
        tier=9,
        tags=["그래프 이론"],
        code="int main() {}",
        feedback="",
        efficiency="good",
        problem_reference="1260",
        tier_name="Silver II",
        language="GNU C++17",
    )
    db.save_language_solution("boj", "1260", "python3", "print(2)")
    pushed = _capture_pushed_files(monkeypatch)

    response = minimal_client.post(f"{_URL}/python3/push")

    assert response.status_code == 409
    assert pushed == []
