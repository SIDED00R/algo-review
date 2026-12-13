"""채점 사이트의 언어 표기와 저장소 파일 확장자 사이의 변환.

이 매핑이 저장소 파일명을 정한다. `.txt` 로 떨어지거나 확장자를 언어로 되돌리지 못하면 rereview 가
"저장된 언어 정보가 없어 파일명을 재현할 수 없습니다"로 재업로드를 거부한다.
"""

from unittest.mock import MagicMock

import pytest

from clients import file_extensions, github


@pytest.mark.parametrize(
    "language,expected",
    [
        # BOJ 의 C 계열 표기에는 표준 연도와 `(Clang)` 이 붙는다.
        ("C99 (Clang)", ".c"),
        # 컴파일러 이름이 앞에 붙어 `c++` 부분문자열이 없는 C++ 표기
        ("GNU G++17 7.3.0", ".cpp"),
        ("PyPy 3-64", ".py"),
        ("Java 11", ".java"),
        ("node.js", ".js"),
        ("Kotlin (JVM)", ".kt"),
        ("Rust 2018", ".rs"),
        ("Go", ".go"),
        ("Ruby", ".rb"),
        ("C#", ".cs"),
        ("PHP", ".php"),
        ("Haskell", ".hs"),
        ("Scala", ".scala"),
        ("Swift", ".swift"),
        ("TypeScript", ".ts"),
        ("F#", ".fs"),
        ("D", ".d"),
        # `go` 를 부분문자열로 찾으면 BOJ 채점 목록의 Golfscript 가 .go 로 걸린다.
        ("Golfscript", ".txt"),
    ],
)
def test_get_file_extension_judge_language_label_returns_extension(language, expected):
    assert file_extensions.get_file_extension(language) == expected


@pytest.mark.parametrize(
    "filename,expected",
    [
        ("A.py", "Python 3"),
        ("A.java", "Java"),
        ("A.cpp", "C++"),
        ("A.c", "C"),
        ("A.js", "JavaScript"),
        ("A.ts", "TypeScript"),
        ("A.kt", "Kotlin"),
        ("A.rs", "Rust"),
        ("A.go", "Go"),
        ("A.rb", "Ruby"),
        ("A.swift", "Swift"),
        ("A.cs", "C#"),
        ("A.php", "PHP"),
        ("A.hs", "Haskell"),
        ("A.scala", "Scala"),
        ("A.fs", "F#"),
        ("A.d", "D"),
        ("A.sql", "MySQL"),
    ],
)
def test_convert_extension_to_language_pushed_extension_returns_language(filename, expected):
    """get_file_extension 이 만드는 확장자마다 언어로 되돌린다. 빠지면 다시 가져온 풀이의 language 가 "" 다."""
    assert file_extensions.convert_extension_to_language(filename) == expected


def test_get_baekjoonhub_problems_pushed_cpp_file_returns_language(monkeypatch):
    """push 한 풀이를 다시 가져올 때 확장자를 언어로 되돌린다. 빈 문자열이면 재업로드가 거부된다."""
    response = MagicMock()
    response.raise_for_status.return_value = None
    response.json.return_value = {"tree": [{"type": "blob", "path": "백준/Gold/1000. A+B/A+B.cpp"}]}
    monkeypatch.setattr(github.requests, "get", lambda *args, **kwargs: response)

    assert github.get_baekjoonhub_problems("me/solutions") == [
        {"problem_id": 1000, "path": "백준/Gold/1000. A+B/A+B.cpp", "language": "C++"}
    ]
