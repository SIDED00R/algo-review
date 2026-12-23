"""에디터 임시 저장 API(`/api/drafts`)의 끝내지 않은 저장본 목록.

임시 저장은 코드를 잃지 않는 것이 목적이다.
"""

import db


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
