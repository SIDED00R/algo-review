"""escape_single_tildes — GFM 이 물결표 한 개 쌍을 취소선으로 그리지 않게 한다."""
from markdown_escape import escape_single_tildes


def test_range_notation_is_escaped():
    # `1~2, 3~4` 를 그대로 두면 GitHub 가 `2, 3` 을 취소선으로 그린다.
    assert escape_single_tildes("1~2, 3~4 구간") == r"1\~2, 3\~4 구간"


def test_double_tilde_strikethrough_is_kept():
    assert escape_single_tildes("~~지운 문장~~ 남김") == "~~지운 문장~~ 남김"


def test_already_escaped_tilde_is_not_escaped_again():
    assert escape_single_tildes(r"1\~2") == r"1\~2"


def test_inline_code_is_left_as_is():
    # 코드 안의 `\~` 는 글자 그대로 보인다 — 연산자 `~x` 가 `\~x` 로 바뀌면 안 된다.
    assert escape_single_tildes("`~x` 와 1~2") == r"`~x` 와 1\~2"
    assert escape_single_tildes("``a ` ~b`` 와 3~4") == r"``a ` ~b`` 와 3\~4"


def test_unmatched_backtick_does_not_hide_tildes():
    assert escape_single_tildes("` 하나 뒤 1~2") == r"` 하나 뒤 1\~2"


def test_fenced_code_block_is_left_as_is():
    text = "앞 1~2\n```python\nx = ~a\ny = 1~2\n```\n뒤 3~4"
    assert escape_single_tildes(text) == "앞 1\\~2\n```python\nx = ~a\ny = 1~2\n```\n뒤 3\\~4"


def test_tilde_fence_and_longer_closing_fence():
    text = "~~~\n~a\n~~~~\n1~2"
    assert escape_single_tildes(text) == "~~~\n~a\n~~~~\n1\\~2"


def test_fence_with_info_string_does_not_close_block():
    # 닫는 펜스에는 정보 문자열이 붙지 않는다 — "```js" 는 블록 안의 글자다.
    text = "```\n~a\n```js\n~b\n```\n1~2"
    assert escape_single_tildes(text) == "```\n~a\n```js\n~b\n```\n1\\~2"
