"""GitHub 마크다운에서 물결표 한 개(`~`)가 취소선이 되지 않게 이스케이프한다.

GFM 은 `~한 개~` 쌍도 취소선으로 그린다 — AI 리뷰의 범위 표기 `1~2, 3~4` 가 README 에서
`2, 3` 취소선으로 보인다. 펜스 코드 블록(목록·인용 안 포함)·한 줄 안의 인라인 코드·URL 은
`\\~` 가 글자 그대로 보이거나 링크가 깨지므로 건드리지 않고, `~~두 개~~` 취소선도 그대로 둔다.
줄 단위로 판정하므로 4칸 들여쓴 코드 블록과 줄을 넘는 인라인 코드 안의 `~` 는 이스케이프된다.
앱 화면은 static/js/safe-html.js 의 renderMarkdown 이 같은 규칙(한 개짜리는 물결표 그대로)으로 그린다.
"""

import re

# 코드 펜스: 들여쓰기·목록 표지(`-`·`1.`)·인용 표지(`>`) 뒤에 같은 글자 3개 이상.
# group(2) 는 뒤따르는 글자(정보 문자열).
_FENCE = re.compile(r"^[ \t]*(?:(?:[-*+]|\d{1,9}[.)])[ \t]+|>[ \t]*)*(`{3,}|~{3,})(.*)$")
# 건드리지 않는 구간: 인라인 코드(백틱 N개로 열고 정확히 N개로 닫는다 — 짝이 없는 백틱은 글자다)·
# 꺾쇠 오토링크·맨 URL.
_PROTECTED = re.compile(
    r"(?<!`)(?P<ticks>`+)(?!`).*?(?<!`)(?P=ticks)(?!`)"
    r"|<[A-Za-z][A-Za-z0-9+.\-]{1,31}:[^\s<>]*>"
    r"|(?:https?://|www\.)[^\s<]+"
)
# `~~` 의 일부이거나 이미 `\~` 인 물결표는 제외한다.
_SINGLE_TILDE = re.compile(r"(?<![~\\])~(?!~)")


def escape_single_tildes(text: str) -> str:
    lines = []
    fence = None  # 열려 있는 코드 펜스(예: "```"). None 이면 코드 블록 밖이다.
    for line in text.split("\n"):
        fence_match = _FENCE.match(line)
        if fence is None:
            # 백틱 펜스의 정보 문자열에는 백틱이 올 수 없다 — 줄 머리의 "```a``` 는 …" 은 인라인 코드다.
            if fence_match and not (fence_match.group(1)[0] == "`" and "`" in fence_match.group(2)):
                fence = fence_match.group(1)
                lines.append(line)
            else:
                lines.append(_escape_outside_protected(line))
            continue
        # 닫는 펜스: 여는 펜스와 같은 글자, 같거나 긴 길이, 뒤에는 공백만.
        if (
            fence_match
            and fence_match.group(1)[0] == fence[0]
            and len(fence_match.group(1)) >= len(fence)
            and not fence_match.group(2).strip()
        ):
            fence = None
        lines.append(line)
    return "\n".join(lines)


def _escape_outside_protected(line: str) -> str:
    pieces = []
    position = 0
    for span in _PROTECTED.finditer(line):
        pieces.append(_SINGLE_TILDE.sub(r"\\~", line[position : span.start()]))
        pieces.append(span.group())
        position = span.end()
    pieces.append(_SINGLE_TILDE.sub(r"\\~", line[position:]))
    return "".join(pieces)
