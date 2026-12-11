"""GitHub 마크다운에서 물결표 한 개(`~`)가 취소선이 되지 않게 이스케이프한다.

GFM 은 `~한 개~` 쌍도 취소선으로 그린다 — AI 리뷰의 범위 표기 `1~2, 3~4` 가 README 에서
`2, 3` 취소선으로 보인다. 코드 블록·인라인 코드 안은 `\\~` 가 글자 그대로 보이므로 건드리지
않고, `~~두 개~~` 취소선도 그대로 둔다. 앱 화면은 static/js/utils.js 의 renderMarkdown 이
같은 규칙(한 개짜리는 물결표 그대로)으로 그린다.
"""
import re

# 코드 펜스: 줄 앞 공백 3칸까지, 같은 글자 3개 이상. group(2) 는 뒤따르는 글자(정보 문자열).
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})(.*)$")
# 인라인 코드: 백틱 N개로 열고 정확히 N개로 닫는다. 짝이 없는 백틱은 글자다.
_CODE_SPAN = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
# `~~` 의 일부이거나 이미 `\~` 인 물결표는 제외한다.
_SINGLE_TILDE = re.compile(r"(?<![~\\])~(?!~)")


def escape_single_tildes(text: str) -> str:
    lines = []
    fence = None  # 열려 있는 코드 펜스(예: "```"). None 이면 코드 블록 밖이다.
    for line in text.split("\n"):
        fence_match = _FENCE.match(line)
        if fence is None:
            if fence_match:
                fence = fence_match.group(1)
                lines.append(line)
            else:
                lines.append(_escape_outside_code_spans(line))
            continue
        # 닫는 펜스: 여는 펜스와 같은 글자, 같거나 긴 길이, 뒤에는 공백만.
        if (fence_match and fence_match.group(1)[0] == fence[0]
                and len(fence_match.group(1)) >= len(fence) and not fence_match.group(2).strip()):
            fence = None
        lines.append(line)
    return "\n".join(lines)


def _escape_outside_code_spans(line: str) -> str:
    pieces = []
    position = 0
    for span in _CODE_SPAN.finditer(line):
        pieces.append(_SINGLE_TILDE.sub(r"\\~", line[position:span.start()]))
        pieces.append(span.group())
        position = span.end()
    pieces.append(_SINGLE_TILDE.sub(r"\\~", line[position:]))
    return "".join(pieces)
