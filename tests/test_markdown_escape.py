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


def test_fence_nested_in_list_is_left_as_is():
    # 하위 목록 속 펜스는 공백 4칸 이상 들여쓴다 — 코드 안 `\~` 는 글자 그대로 보인다.
    text = "1. 개선\n   - 입력\n     ```python\n     x = ~a  # 1~N\n     ```\n1~2"
    assert escape_single_tildes(text) == "1. 개선\n   - 입력\n     ```python\n     x = ~a  # 1~N\n     ```\n1\\~2"


def test_fence_on_list_marker_or_quote_line_is_left_as_is():
    text = "- ```python\n  x = ~a\n  ```\n- 1~2"
    assert escape_single_tildes(text) == "- ```python\n  x = ~a\n  ```\n- 1\\~2"
    text = "> ```\n> x = ~a\n> ```\n1~2"
    assert escape_single_tildes(text) == "> ```\n> x = ~a\n> ```\n1\\~2"


def test_list_item_text_is_not_mistaken_for_fence():
    text = "- 1~2, 3~4\n  - 하위 1~2, 3~4\n    - 4칸 하위 1~2, 3~4"
    assert escape_single_tildes(text) == "- 1\\~2, 3\\~4\n  - 하위 1\\~2, 3\\~4\n    - 4칸 하위 1\\~2, 3\\~4"


def test_triple_backtick_inline_code_at_line_start_is_not_a_fence():
    # 백틱 펜스의 정보 문자열에는 백틱이 올 수 없다 — 줄 머리의 "```a~b```" 는 인라인 코드다.
    assert (
        escape_single_tildes("```a~b``` 는 인라인 코드\n범위 1~2, 3~4") == "```a~b``` 는 인라인 코드\n범위 1\\~2, 3\\~4"
    )
    text = "```x``` 처럼 쓴다\n```\ny = ~a\n```\n뒤 1~2, 3~4"
    assert escape_single_tildes(text) == "```x``` 처럼 쓴다\n```\ny = ~a\n```\n뒤 1\\~2, 3\\~4"


def test_urls_are_left_as_is():
    # GitHub 오토링크는 백슬래시 이스케이프를 풀지 않는다 — `\~` 가 주소에 들어가 링크가 깨진다.
    assert escape_single_tildes("https://a.com/~user 와 1~2") == r"https://a.com/~user 와 1\~2"
    assert escape_single_tildes("<https://a.com/~user> 와 1~2") == r"<https://a.com/~user> 와 1\~2"
    assert escape_single_tildes("www.a.com/~user 와 1~2") == r"www.a.com/~user 와 1\~2"
