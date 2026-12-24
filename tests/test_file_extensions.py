"""채점 사이트의 언어 표기와 저장소 파일 확장자 사이의 변환.

이 매핑이 저장소 파일명을 정한다. 다시 가져올 때 확장자를 언어로 되돌리지 못하면 language 가 비고,
rereview 가 재업로드를 거부한다.
"""

from unittest.mock import MagicMock

import pytest

from clients import file_extensions, github


@pytest.mark.parametrize(
    "language,expected",
    [
        # BOJ 의 C 계열 표기에는 표준 연도와 `(Clang)` 이 붙는다.
        ("C99 (Clang)", ".c"),
        ("GNU G++17 7.3.0", ".cpp"),
        ("PyPy 3-64", ".py"),
        ("node.js", ".js"),
        # `java` 를 품고 있다.
        ("JavaScript", ".js"),
        ("Golfscript", ".txt"),
    ],
)
def test_get_file_extension_ambiguous_judge_label_returns_extension(language, expected):
    assert file_extensions.get_file_extension(language) == expected


def test_get_baekjoonhub_problems_pushed_cpp_file_returns_language(monkeypatch):
    """push 한 풀이를 다시 가져올 때 확장자를 언어로 되돌린다. 빈 문자열이면 재업로드가 거부된다."""
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"tree": [{"type": "blob", "path": "백준/Gold/1000. A+B/A+B.cpp"}]}
    monkeypatch.setattr(github.requests, "get", lambda *args, **kwargs: response)

    assert github.get_baekjoonhub_problems("me/solutions") == [
        {"problem_id": 1000, "path": "백준/Gold/1000. A+B/A+B.cpp", "language": "C++"}
    ]
