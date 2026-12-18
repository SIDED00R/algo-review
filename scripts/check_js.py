"""JS 정적 검사 — 구문, 최상위 선언 충돌, index.html 로드 누락.

사용법: python scripts/check_js.py [JS 폴더] [HTML 파일] [CSS 폴더]
하나라도 걸리면 1 로 끝난다.
"""

import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

# 줄 맨 앞의 최상위 선언만 본다. 키워드 바로 뒤의 이름 하나만 잡는다(`let a, b` 의 b 는 node 합본 파싱이 잡는다).
LEXICAL_DECLARATION = re.compile(r"(?:const|let|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.ASCII)
HOISTED_DECLARATION = re.compile(r"(?:(?:async\s+)?function|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)", re.ASCII)
ERROR_LINE_NUMBER = re.compile(r":([0-9]+)$")


def _check_syntax(files: list[Path]) -> bool:
    print("== 구문 검사 ==")
    if shutil.which("node") is None:
        # 아래 두 검사는 node 없이도 돈다.
        print("  node 가 없어 건너뜁니다(로컬). CI 에서는 반드시 실행됩니다.")
        if os.environ.get("CI") == "true":
            print("  CI 인데 node 가 없습니다 — setup-node 스텝을 확인하세요.")
            sys.exit(1)
        return True
    passed = True
    # Node 는 스크립트를 하나만 받는다 — 여러 파일을 넘기면 첫 파일만 검사한다.
    for file in files:
        if subprocess.run(["node", "--check", file.as_posix()]).returncode != 0:
            print(f"  구문 오류: {file.as_posix()}")
            passed = False
    print(f"  {len(files)}개 파일 검사 완료")
    return _check_combined_scope(files) and passed


def _check_combined_scope(files: list[Path]) -> bool:
    # 브라우저는 이 파일들을 하나의 전역 렉시컬 환경에서 평가한다 — 합본을 파싱해야 전역 스코프 충돌이 보인다.
    # 확장자는 `.js` 여야 한다(Node 22 는 확장자로 모듈 타입을 판정한다). package.json 이 없어 CommonJS 로 파싱된다.
    with tempfile.TemporaryDirectory() as temporary_directory:
        combined = Path(temporary_directory) / "_all.js"
        # 파일마다 개행을 덧붙인다 — 마지막 줄이 주석이면 다음 파일 첫 줄이 삼켜진다.
        combined.write_bytes(b"".join(file.read_bytes() + b"\n" for file in files))
        result = subprocess.run(
            ["node", "--check", str(combined)], capture_output=True, text=True, encoding="utf-8", errors="replace"
        )
    if result.returncode == 0:
        print("  전역 스코프 합본 파싱도 통과")
        return True
    print("  전역 스코프에서 충돌합니다 (파일별로는 통과):")
    for line in result.stderr.splitlines():
        print(f"    {line}")
    print(_locate_combined_error(files, result.stderr))
    return False


def _locate_combined_error(files: list[Path], error_output: str) -> str:
    """합본 줄번호를 원래 파일로 되돌린다. 매핑에 실패해도 그렇다고 말한다 — 어느 파일인지 모른 채 1 로 끝나지 않게."""
    first_line = (error_output.splitlines() or [""])[0]
    match = ERROR_LINE_NUMBER.search(first_line)
    if match:
        bad_line = int(match.group(1))
        offset = 0
        for file in files:
            # 합본에서 파일마다 덧붙인 개행 한 줄을 더한다.
            offset += file.read_bytes().count(b"\n") + 1
            if bad_line <= offset:
                return f"    → {file.as_posix()} 부근 (합본 {bad_line}행)"
    return f"    → 원본 파일 매핑 실패 (합본 {match.group(1) if match else '?'}행, node 출력 형식 확인)"


def _check_top_level_declarations(files: list[Path]) -> bool:
    print("== 최상위 선언 충돌 검사 ==")
    # ECMA-262 GlobalDeclarationInstantiation 기준 SyntaxError 조합:
    #   let/const/class 끼리 중복        → SyntaxError
    #   let/const/class × function/var   → SyntaxError
    #   function 끼리 / var 끼리         → 합법
    # node 없이도 동작한다.
    lexical: list[str] = []
    hoisted: set[str] = set()
    for file in files:
        for line in file.read_text(encoding="utf-8").split("\n"):
            if match := LEXICAL_DECLARATION.match(line):
                lexical.append(match.group(1))
            elif match := HOISTED_DECLARATION.match(line):
                hoisted.add(match.group(1))
    lexical_duplicates = sorted({name for name in lexical if lexical.count(name) > 1})
    cross_conflicts = sorted(set(lexical) & hoisted)
    if lexical_duplicates:
        print("  렉시컬 선언(let/const/class)이 중복됩니다 — 전체 스크립트가 SyntaxError 로 죽습니다:")
        for name in lexical_duplicates:
            print(f"    {name}")
    if cross_conflicts:
        print("  같은 이름이 렉시컬 선언과 function/var 선언 양쪽에 있습니다 — 이것도 SyntaxError 입니다:")
        for name in cross_conflicts:
            print(f"    {name}")
    if lexical_duplicates or cross_conflicts:
        return False
    print(f"  충돌 없음 (렉시컬 {len(set(lexical))} 개 · function/var {len(hoisted)} 개)")
    return True


def _check_html_references(files: list[Path], html_file: Path, css_directory: Path) -> bool:
    print(f"== {html_file.as_posix()} 로드 누락 검사 ==")
    # JS·CSS 가 index.html 에 `?v=` 와 함께 참조되는지 본다.
    # 목록이 비면 검사가 성립하지 않는다 — 개수를 먼저 확인한다.
    css_files = sorted(css_directory.glob("*.css"))
    if not css_files:
        print(f"  검사할 CSS 가 없습니다 — 경로가 맞습니까? ({css_directory.as_posix()})")
        sys.exit(1)
    html = html_file.read_text(encoding="utf-8")
    missing = [
        f"{file.parent.name}/{file.name}"
        for file in [*files, *css_files]
        if f"{file.parent.name}/{file.name}?v=" not in html
    ]
    if not missing:
        print("  전부 참조됨")
        return True
    print(f"  {html_file.as_posix()} 이 참조하지 않는 자산이 있습니다:")
    for asset in missing:
        print(f"    {asset}")
    return False


def main() -> None:
    # node 가 직접 내보내는 오류(UTF-8)와 섞여도 순서와 인코딩이 맞도록 줄마다 UTF-8 로 내보낸다.
    # Windows 에서 파이프로 받으면 기본 인코딩이 cp949 라 `—` 를 쓰다 죽는다.
    sys.stdout.reconfigure(encoding="utf-8", line_buffering=True)
    parser = argparse.ArgumentParser(description="JS 정적 검사 — 구문, 최상위 선언 충돌, index.html 로드 누락")
    parser.add_argument("js_directory", nargs="?", default="static/js", type=Path)
    parser.add_argument("html_file", nargs="?", default="static/index.html", type=Path)
    parser.add_argument("css_directory", nargs="?", default="static/css", type=Path)
    arguments = parser.parse_args()

    files = sorted(arguments.js_directory.glob("*.js"))
    if not files:
        print(f"검사할 파일이 없습니다 — 경로가 맞습니까? ({arguments.js_directory.as_posix()})")
        sys.exit(1)
    passed = _check_syntax(files)
    passed = _check_top_level_declarations(files) and passed
    passed = _check_html_references(files, arguments.html_file, arguments.css_directory) and passed
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
