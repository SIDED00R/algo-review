"""push_files_to_github 의 기본 브랜치 결정."""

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


def _accept_post(url, **kwargs):
    return _Response(201, {"sha": "newsha"})


def _install_fake_github(monkeypatch, default_branch: str) -> list[str]:
    """default_branch 만 존재하는 저장소를 흉내낸다. PATCH 한 URL 목록을 돌려준다."""
    patched_urls = []

    def _get(url, **kwargs):
        if url == "https://api.github.com/repos/u/r":
            return _Response(200, {"default_branch": default_branch})
        if "/git/ref/heads/" in url:
            branch = url.rsplit("/", 1)[1]
            if branch != default_branch:
                return _Response(404)
            return _Response(200, {"object": {"sha": "headsha"}})
        return _Response(200, {"tree": {"sha": "treesha"}})

    def _patch(url, **kwargs):
        patched_urls.append(url)
        branch = url.rsplit("/", 1)[1]
        return _Response(200 if branch == default_branch else 404)

    monkeypatch.setattr(github.requests, "get", _get)
    monkeypatch.setattr(github.requests, "post", _accept_post)
    monkeypatch.setattr(github.requests, "patch", _patch)
    return patched_urls


@pytest.mark.parametrize(
    "default_branch,expected_patch_url",
    [
        ("main", "https://api.github.com/repos/u/r/git/refs/heads/main"),
        ("develop", "https://api.github.com/repos/u/r/git/refs/heads/develop"),
    ],
    ids=["main", "develop"],
)
def test_push_files_to_github_default_branch_main_or_develop_patches_that_branch(
    monkeypatch, default_branch, expected_patch_url
):
    patched_urls = _install_fake_github(monkeypatch, default_branch)

    assert github.push_files_to_github("u/r", "tok", _FILES, "msg") is True
    assert patched_urls == [expected_patch_url]
