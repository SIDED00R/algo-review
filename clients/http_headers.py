"""외부 사이트 요청이 공유하는 HTTP 헤더 값과 그 검사."""

# 헤더 나머지는 사이트마다 다르므로 UA 만 공유한다.
BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)


def require_header_value(name: str, value: str) -> str:
    """헤더에 넣을 키나 토큰을 그대로 돌려준다. 넣을 수 없는 글자가 있으면 값 없이 name 만 적은 ValueError.

    그대로 보내면 HTTP 라이브러리가 값을 문구에 적은 예외를 던져 키가 응답이나 로그에 실린다.
    """
    if not (value.isascii() and value.isprintable()) or value != value.strip():
        raise ValueError(f"{name} 값에 줄바꿈, 앞뒤 공백, 한글처럼 쓸 수 없는 글자가 있습니다. 다시 복사해주세요.")
    return value
