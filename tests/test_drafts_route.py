"""에디터 임시 저장 API(`/api/drafts/{key}`)의 덮어쓰기와 삭제.

임시 저장은 코드를 잃지 않는 것이 목적이다. 키가 섞이거나 빈 값이 남으면 기능이 있는 채로 목적을 잃는다.
"""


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
