"""비슷한 지난 지적 찾기 — 틀려도 화면에는 그럴듯한 목록이 보여 겉으로 드러나지 않는다."""

import math
from types import SimpleNamespace

import pytest
from openai import APIConnectionError

import db
from config import settings
from llm import similar_weaknesses

# 문장 → '큐를 리스트로 구현' 벡터와의 코사인 유사도. 거리는 1 에서 이 값을 뺀 것이다.
_SIMILARITY_BY_TEXT = {
    "큐를 리스트로 구현": 1.0,
    "맨 앞 원소를 직접 삭제": 0.95,
    "기준보다 조금 가까운 지적": 0.91,
    "기준보다 조금 먼 지적": 0.89,
}


def _embed(*, input, **_):
    similarities = [_SIMILARITY_BY_TEXT[text.removeprefix("task: sentence similarity | query: ")] for text in input]
    return SimpleNamespace(
        data=[
            SimpleNamespace(embedding=[similarity, math.sqrt(1 - similarity**2), *[0.0] * 766])
            for similarity in similarities
        ]
    )


@pytest.fixture
def embedding_api(monkeypatch):
    """임베딩 API 만 대신한다. create 를 바꾸면 실패를 흉내 낼 수 있다."""
    api = SimpleNamespace(create=_embed)
    monkeypatch.setattr(settings, "openai_embedding_model", "gemini-embedding-2")
    monkeypatch.setattr(similar_weaknesses, "get_client", lambda: SimpleNamespace(embeddings=api))
    return api


def _save_review(problem_id: int, weakness: str) -> int:
    return db.save_review(problem_id, f"문제 {problem_id}", 5, [], "print(1)", "", "poor", weaknesses=[weakness])


def test_find_similar_weaknesses_other_past_problems_returned_nearest_first(embedding_api, at_time):
    at_time("2026-08-21T00:00:00")
    _save_review(1000, "기준보다 조금 먼 지적")
    _save_review(1001, "기준보다 조금 가까운 지적")
    _save_review(1002, "맨 앞 원소를 직접 삭제")
    at_time("2026-09-03T00:00:00")
    review_id = _save_review(2000, "큐를 리스트로 구현")

    groups = similar_weaknesses.find_similar_weaknesses(review_id)

    assert [(group["weakness"], group["problem_count"]) for group in groups] == [("큐를 리스트로 구현", 2)]
    assert [(item["title"], item["text"]) for item in groups[0]["items"]] == [
        ("문제 1002", "맨 앞 원소를 직접 삭제"),
        ("문제 1001", "기준보다 조금 가까운 지적"),
    ]


def test_find_similar_weaknesses_same_problem_and_later_reviews_excluded(embedding_api, at_time):
    at_time("2026-08-21T00:00:00")
    _save_review(2000, "맨 앞 원소를 직접 삭제")
    at_time("2026-09-03T00:00:00")
    review_id = _save_review(2000, "큐를 리스트로 구현")
    at_time("2026-09-04T00:00:00")
    _save_review(3000, "큐를 리스트로 구현")

    assert similar_weaknesses.find_similar_weaknesses(review_id) == []


def test_find_similar_weaknesses_other_model_vector_ignored_until_replaced(at_time):
    at_time("2026-08-21T00:00:00")
    past_id = _save_review(1000, "맨 앞 원소를 직접 삭제")
    at_time("2026-09-03T00:00:00")
    review_id = _save_review(2000, "큐를 리스트로 구현")
    vector = [1.0] * 768
    db.save_weakness_embeddings("old-model", [(past_id, 0, vector), (review_id, 0, vector)])

    assert db.find_similar_weaknesses(review_id, "new-model", 0.1) == []

    db.save_weakness_embeddings("new-model", [(review_id, 0, vector)])

    assert db.find_similar_weaknesses(review_id, "new-model", 0.1) == []

    db.save_weakness_embeddings("new-model", [(past_id, 0, vector)])

    assert [match["review_id"] for match in db.find_similar_weaknesses(review_id, "new-model", 0.1)] == [past_id]


def _fail_to_embed(**_):
    raise APIConnectionError(request=None)


def test_find_similar_weaknesses_api_failure_uses_stored_vectors(embedding_api, at_time):
    at_time("2026-08-21T00:00:00")
    _save_review(1000, "맨 앞 원소를 직접 삭제")
    at_time("2026-09-03T00:00:00")
    review_id = _save_review(2000, "큐를 리스트로 구현")
    similar_weaknesses.find_similar_weaknesses(review_id)
    at_time("2026-09-04T00:00:00")
    unembedded_id = _save_review(3000, "큐를 리스트로 구현")

    embedding_api.create = _fail_to_embed

    assert similar_weaknesses.find_similar_weaknesses(review_id)[0]["problem_count"] == 1
    assert similar_weaknesses.find_similar_weaknesses(unembedded_id) == []
