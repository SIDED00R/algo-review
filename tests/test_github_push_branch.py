"""push_files_to_github 의 기본 브랜치 결정.

GET 으로 알아낸 브랜치를 마지막 PATCH 까지 그대로 쓴다. PATCH 에서 다시 추측하면 없는 ref 에
대한 PATCH 가 404 로 실패하고, 그 시점엔 tree·commit 객체가 이미 만들어져 고아로 남는다.
"""

import pytest

from clients import github

_FILES = [{"path": "1000/1000.py", "content": "print(1)"}]


class _Response:
    def __init__(self, status=200, payload=None):
        self.status_code = status
        self._payload = payload or {}

    def json(self):
        return self._payload

    def raise_for_status(self):
        if self.status_code >= 400:
            raise AssertionError(f"raise_for_status: {self.status_code}")


def _install_fake_github(monkeypatch, default_branch: str) -> list[str]:
    """default_branch 만 존재하는 저장소를 흉내낸다. PATCH 한 URL 목록을 돌려준다."""
    patched_urls = []

    def _get(url, **kwargs):
        if "/git/ref/heads/" in url:
            branch = url.rsplit("/", 1)[1]
            if branch != default_branch:
                return _Response(404)
            return _Response(200, {"object": {"sha": "headsha"}})
        return _Response(200, {"tree": {"sha": "treesha"}})

    def _post(url, **kwargs):
        return _Response(201, {"sha": "newsha"})

    def _patch(url, **kwargs):
        patched_urls.append(url)
        branch = url.rsplit("/", 1)[1]
        return _Response(200 if branch == default_branch else 404)

    monkeypatch.setattr(github.requests, "get", _get)
    monkeypatch.setattr(github.requests, "post", _post)
    monkeypatch.setattr(github.requests, "patch", _patch)
    return patched_urls


@pytest.mark.parametrize(
    "default_branch,expected_patch_url",
    [
        ("main", "https://api.github.com/repos/u/r/git/refs/heads/main"),
        ("master", "https://api.github.com/repos/u/r/git/refs/heads/master"),
    ],
    ids=["main", "master"],
)
def test_push_files_to_github_patches_only_the_found_default_branch(monkeypatch, default_branch, expected_patch_url):
    patched_urls = _install_fake_github(monkeypatch, default_branch)

    assert github.push_files_to_github("u/r", "tok", _FILES, "msg") is True
    assert patched_urls == [expected_patch_url]
