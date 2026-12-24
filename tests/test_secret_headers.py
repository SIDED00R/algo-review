"""헤더에 넣을 수 없는 키와 토큰이 응답, 로그, 예외 문구에 실리지 않는 것.

키를 복사하다 줄바꿈이 섞이면 생긴다.
"""

import pytest

from clients.github import (
    get_github_user,
    get_github_user_repositories,
    get_raw_github_content,
    push_file_to_github,
    push_files_to_github,
)
from clients.http_headers import require_header_value
from config import settings
from llm.llm_client import get_client

_SECRET = "SECRETVALUE"


@pytest.mark.parametrize("value", [f"a\n{_SECRET}", f"{_SECRET} ", f"{_SECRET}가"])
def test_require_header_value_unsendable_raises_without_value(value):
    with pytest.raises(ValueError) as raised:
        require_header_value("키", value)

    assert _SECRET not in str(raised.value)


def test_import_github_token_with_newline_not_in_response(client):
    response = client.post("/api/import-github", json={"repository": "user/repository", "token": f"a\n{_SECRET}"})

    assert response.status_code == 400
    assert _SECRET not in response.text


@pytest.mark.parametrize(
    "push",
    [
        pytest.param(
            lambda token: push_file_to_github("user/repository", token, "main.py", "print(1)", "message"),
            id="one_file",
        ),
        pytest.param(
            lambda token: push_files_to_github(
                "user/repository", token, [{"path": "main.py", "content": "print(1)"}], "message"
            ),
            id="file_bundle",
        ),
    ],
)
def test_push_to_github_token_with_newline_not_in_log(caplog, push):
    pushed = push(f"a\n{_SECRET}")

    assert pushed is False
    assert "user/repository" in caplog.text
    assert _SECRET not in caplog.text


@pytest.mark.parametrize(
    "request_github",
    [
        pytest.param(get_github_user, id="user"),
        pytest.param(get_github_user_repositories, id="user_repositories"),
        pytest.param(lambda token: get_raw_github_content("user/repository", "main.py", token), id="raw_content"),
    ],
)
def test_github_request_token_with_newline_raises_without_token(request_github):
    with pytest.raises(ValueError) as raised:
        request_github(f"a\n{_SECRET}")

    assert _SECRET not in str(raised.value)


def test_problem_lookup_solved_ac_key_with_newline_not_in_log(client, monkeypatch, caplog):
    monkeypatch.setattr(settings, "solved_ac_client_id", "id")
    monkeypatch.setattr(settings, "solved_ac_client_secret", f"a\n{_SECRET}")

    response = client.get("/api/problem/lookup", params={"platform": "boj", "reference": "1000"})

    assert response.status_code == 502
    assert "ValueError" in caplog.text
    assert _SECRET not in caplog.text


def test_get_client_openai_key_with_newline_raises_without_key(monkeypatch):
    monkeypatch.setattr(settings, "openai_api_key", f"a\n{_SECRET}")

    with pytest.raises(ValueError) as raised:
        get_client()

    assert _SECRET not in str(raised.value)
