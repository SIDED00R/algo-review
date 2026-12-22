"""에디터 임시 저장 API(`/api/drafts`)의 덮어쓰기와 삭제, 끝내지 않은 저장본 목록.

임시 저장은 코드를 잃지 않는 것이 목적이다. 키가 섞이거나 빈 값이 남으면 기능이 있는 채로 목적을 잃는다.
"""

import db


def test_save_draft_same_key_overwrites_code(client):
    client.post("/api/drafts/main", json={"code": "a = 1", "language": "Python 3"})
    client.post("/api/drafts/main", json={"code": "a = 2", "language": "Python 3"})
    assert client.get("/api/drafts/main").json()["code"] == "a = 2"


def test_save_draft_blank_code_deletes_draft(client):
    client.post("/api/drafts/codeforces:4A", json={"code": "x = 1", "language": "Python 3"})
    response = client.post("/api/drafts/codeforces:4A", json={"code": "   \n", "language": "Python 3"})
    # 지웠다는 신호가 updated_at=None 이다.
    assert response.json()["updated_at"] is None
    assert client.get("/api/drafts/codeforces:4A").json()["code"] == ""


def test_save_draft_different_keys_keep_separate_code(client):
    """문제마다 자리가 다르다 — 한 문제에 쓴 코드가 다른 문제의 저장본을 덮으면 안 된다."""
    client.post("/api/drafts/codeforces:4A", json={"code": "aaa", "language": ""})
    client.post("/api/drafts/codeforces:1352G", json={"code": "bbb", "language": ""})
    assert client.get("/api/drafts/codeforces:4A").json()["code"] == "aaa"
    assert client.get("/api/drafts/codeforces:1352G").json()["code"] == "bbb"


def test_list_unfinished_drafts_edited_after_review_kept(client, at_time):
    """리뷰 뒤에 고친 코드까지 끝난 것으로 보면 쓰던 코드가 목록에서 조용히 사라진다."""
    at_time("2024-01-01T00:00:00")
    db.save_draft("boj:1000", "a = 1")
    db.save_draft("boj:2000", "a = 1")
    at_time("2024-01-02T00:00:00")
    db.save_review(1000, "리뷰로 끝낸 문제", 5, [], "a = 1", "", "good")
    db.save_review(2000, "리뷰 뒤에 고친 문제", 5, [], "a = 1", "", "good")
    at_time("2024-01-03T00:00:00")
    db.save_draft("boj:2000", "a = 2")

    drafts = client.get("/api/drafts").json()["drafts"]
    assert [draft["draft_key"] for draft in drafts] == ["boj:2000"]


def test_list_unfinished_drafts_language_draft_ends_with_its_own_solution(client, at_time):
    """언어별 풀이 초안은 그 언어의 풀이를 저장해야 끝난다. 원래 풀이의 리뷰나 다른 언어의 풀이로는 끝나지 않는다."""
    at_time("2024-01-01T00:00:00")
    db.save_draft("boj:1260:cpp", "int main() {}")
    db.save_draft("boj:1260:golang", "package main")
    at_time("2024-01-02T00:00:00")
    db.save_review(1260, "DFS와 BFS", 9, [], "print(1)", "", "good")
    db.save_language_solution("boj", "1260", "cpp", "int main() {}")

    drafts = client.get("/api/drafts").json()["drafts"]
    assert [(draft["problem_reference"], draft["solution_language"]) for draft in drafts] == [("1260", "golang")]
