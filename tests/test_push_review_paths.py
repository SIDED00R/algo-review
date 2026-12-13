"""GitHub 에 커밋할 경로. 받은 제목과 문제 번호가 사용자 저장소의 폴더 이름이 된다."""

import db
from routes import github_push, repository_upload


def _capture_pushed_paths(monkeypatch) -> list:
    """push 를 대역으로 바꾼다. 커밋마다 파일 경로 목록을 담는 목록을 돌려준다."""
    pushed = []
    monkeypatch.setattr(
        repository_upload.api_client,
        "push_files_to_github",
        lambda repository, token, files, message: pushed.append([file["path"] for file in files]) or True,
    )
    return pushed


def test_push_review_bundle_slash_in_title_stays_in_one_folder(monkeypatch):
    """제목의 `/` 가 폴더를 늘리면 재가져오기(clients.github 의 4세그먼트 규약)가 그 문제를 빠뜨린다."""
    pushed = _capture_pushed_paths(monkeypatch)

    repository_upload.push_review_bundle(
        "owner/repo",
        "token",
        platform="boj",
        problem_reference="1806",
        title="부분합/합계",
        tier_name="Gold IV",
        tags=[],
        language="Python 3",
        code="print(1)",
        description="본문",
    )

    assert pushed == [["백준/Gold/1806번. 부분합-합계/README.md", "백준/Gold/1806번. 부분합-합계/1806.py"]]


def test_api_push_review_non_numeric_boj_reference_returns_400_without_push(minimal_application, monkeypatch):
    """url 과 본문을 함께 보내 URL 조립과 스크래핑을 건너뛰어도 검증에 걸린다."""
    pushed = _capture_pushed_paths(monkeypatch)
    db.save_github_settings(access_token="token", github_username="me", target_repository="owner/repo")

    response = minimal_application(github_push.router).post(
        "/api/push-review",
        json={
            "platform": "boj",
            "problem_reference": "abc",
            "title": "A+B",
            "tier_name": "Bronze V",
            "code": "print(1)",
            "language": "Python 3",
            "url": "https://boj.kr/1000",
            "description": "본문",
        },
    )

    assert response.status_code == 400
    assert pushed == []
