"""/api/push-review 입력 상한. 받은 값이 사용자 저장소의 경로, 커밋 메시지, README 가 된다."""

import pytest

import db
from routes import github_push, repository_upload

_REQUEST = {
    "platform": "boj",
    "problem_reference": "1000",
    "title": "A+B",
    "tier_name": "Bronze V",
    "code": "print(1)",
    "language": "Python 3",
    "url": "https://www.acmicpc.net/problem/1000",
    "description": "본문",
}


@pytest.mark.parametrize(
    "field,value",
    [
        ("code", "a" * 50_001),
        ("title", "a" * 201),
        ("tier_name", "a" * 201),
        ("url", "https://" + "a" * 493),
        ("tags", ["a"] * 31),
        ("tags", ["a" * 101]),
        ("description", "a" * 100_001),
        ("input_description", "a" * 100_001),
        ("output_description", "a" * 100_001),
    ],
    ids=[
        "code",
        "title",
        "tier_name",
        "url",
        "tag_count",
        "tag_length",
        "description",
        "input_description",
        "output_description",
    ],
)
def test_api_push_review_field_over_limit_returns_422_without_push(minimal_application, monkeypatch, field, value):
    pushed = []
    monkeypatch.setattr(
        repository_upload.api_client,
        "push_files_to_github",
        lambda repository, token, files, message: pushed.append(message) or True,
    )
    db.save_github_settings(access_token="token", github_username="me", target_repository="me/solutions")

    response = minimal_application(github_push.router).post("/api/push-review", json={**_REQUEST, field: value})

    assert response.status_code == 422
    assert pushed == []
