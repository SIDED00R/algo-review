"""채점 사이트의 제출 언어 표기와 저장소 파일 확장자 사이의 변환."""

import re

# BOJ 는 `C99`·`C11`·`C90`(+ `(Clang)` 변종), CF 는 `GNU C11`, 프론트는 `C` 를 쓴다.
# 놓치면 확장자가 .txt 가 된다. 그 풀이를 다시 가져오면 언어가 비어 rereview 가 재업로드를 거부한다.
_C_LANGUAGE = re.compile(r"(?:^|\s)c(?:\d+|2x)?(?:\s|$)")
# C++ 은 컴파일러 이름이 앞에 붙어 `c++` 부분문자열이 없는 표기가 많다 — CF 는
# `GNU G++17 7.3.0`, BOJ 는 `Clang++17`. `c++` 만 찾으면 둘 다 .txt 로 떨어진다.
_CPP_LANGUAGE = re.compile(r"(?:c|g|clang)\+\+")
# `go` 를 부분문자열로 찾으면 `Algol 68`·`Golfscript` 가 .go 로 걸린다 — 단어로 본다.
_GO_LANGUAGE = re.compile(r"(?:^|\s)(?:go|golang)(?:\s|$)")
# `d` 도 같은 이유로 단어 경계가 필요하다 — `"d " in lowered` 는 `Standard ML`·`Second Language`
# 를 .d 로 잡는다. BOJ 채점 목록의 실제 표기는 `D`·`D DMD32 v2.101.2` 다.
_D_LANGUAGE = re.compile(r"(?:^|\s)d(?:\s|$)")


def get_file_extension(language: str) -> str:
    """제출 언어 표기를 파일 확장자로 바꾼다. 모르는 언어는 `.txt` 다."""
    lowered = (language or "").lower()
    # 앱의 "MySQL" 과 LeetCode 의 mysql·mssql·postgresql·oraclesql 을 모두 받는다.
    if "sql" in lowered:
        return ".sql"
    if _CPP_LANGUAGE.search(lowered) or "c plus" in lowered:
        return ".cpp"
    if "python" in lowered or "pypy" in lowered:
        return ".py"
    if "java" in lowered and "javascript" not in lowered:
        return ".java"
    if "javascript" in lowered or "node" in lowered:
        return ".js"
    if "kotlin" in lowered:
        return ".kt"
    if "rust" in lowered:
        return ".rs"
    if _GO_LANGUAGE.search(lowered):
        return ".go"
    if "ruby" in lowered:
        return ".rb"
    if "c#" in lowered or "csharp" in lowered:
        return ".cs"
    if _C_LANGUAGE.search(lowered):
        return ".c"
    if "php" in lowered:
        return ".php"
    if "haskell" in lowered:
        return ".hs"
    if "scala" in lowered:
        return ".scala"
    if "swift" in lowered:
        return ".swift"
    if "typescript" in lowered:
        return ".ts"
    if "f#" in lowered:
        return ".fs"
    if _D_LANGUAGE.search(lowered):
        return ".d"
    return ".txt"


def convert_extension_to_language(filename: str) -> str:
    """확장자에서 언어를 되돌린다. get_file_extension 이 만드는 모든 확장자를 받아야 한다.

    빠뜨리면 그 언어로 push 한 풀이를 다시 가져올 때 language 가 빈 문자열이 된다.
    """
    language_by_extension = {
        ".py": "Python 3",
        ".java": "Java",
        ".cpp": "C++",
        ".cc": "C++",
        ".c": "C",
        ".js": "JavaScript",
        ".ts": "TypeScript",
        ".kt": "Kotlin",
        ".rs": "Rust",
        ".go": "Go",
        ".rb": "Ruby",
        ".swift": "Swift",
        ".cs": "C#",
        ".php": "PHP",
        ".hs": "Haskell",
        ".scala": "Scala",
        ".fs": "F#",
        ".d": "D",
        # 방언은 확장자에 남지 않는다 — 앱의 SQL 언어 옵션인 MySQL 로 되돌린다.
        ".sql": "MySQL",
    }
    for extension, language in language_by_extension.items():
        if filename.endswith(extension):
            return language
    return ""
