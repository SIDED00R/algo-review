"""GitHub API 로 나가는 저장소 경로가 URL 로 인코딩되는지.

폴더명에 문제 제목이 그대로 들어간다. 제목의 `?` 는 쿼리 구분자, `#` 는 프래그먼트 구분자라,
인코딩하지 않으면 README 와 코드의 PUT 이 같은 잘린 경로를 가리켜 뒤에 올라간 것이 앞을 덮어쓴다.
GitHub 는 양쪽 모두 2xx 를 주므로 호출부는 성공으로 집계한다.
"""

from unittest.mock import MagicMock

from clients import github as gh


def test_push_file_to_github_title_with_query_and_fragment_chars_puts_to_encoded_path(monkeypatch):
    put_urls = []

    def fake_get(url, **kwargs):
        resp = MagicMock()
        resp.status_code = 404
        return resp

    def fake_put(url, **kwargs):
        put_urls.append(url)
        resp = MagicMock()
        resp.status_code = 201
        resp.raise_for_status.return_value = None
        return resp

    monkeypatch.setattr(gh.requests, "get", fake_get)
    monkeypatch.setattr(gh.requests, "put", fake_put)

    assert gh.push_file_to_github("me/solutions", "t", "Codeforces/20C. Tag#1?/README.md", "x", "m") is True
    assert put_urls == ["https://api.github.com/repos/me/solutions/contents/Codeforces/20C.%20Tag%231%3F/README.md"]
