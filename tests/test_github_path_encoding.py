"""GitHub API 로 나가는 저장소 경로가 URL 로 인코딩되는지."""

from unittest.mock import MagicMock

from clients import github


def _return_not_found(url, **kwargs):
    response = MagicMock()
    response.status_code = 404
    return response


def test_push_file_to_github_title_with_query_and_fragment_characters_puts_to_encoded_path(monkeypatch):
    put_urls = []

    def fake_put(url, **kwargs):
        put_urls.append(url)
        response = MagicMock()
        response.status_code = 201
        response.raise_for_status.return_value = None
        return response

    monkeypatch.setattr(github.requests, "get", _return_not_found)
    monkeypatch.setattr(github.requests, "put", fake_put)

    assert github.push_file_to_github("me/solutions", "t", "Codeforces/20C. Tag#1?/README.md", "x", "m") is True
    assert put_urls == ["https://api.github.com/repos/me/solutions/contents/Codeforces/20C.%20Tag%231%3F/README.md"]
