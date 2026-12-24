"""외부 클라이언트가 던지는 예외 — 라우터가 상태코드로 매핑한다."""


class UpstreamUnavailableError(ValueError):
    """외부 서비스에서 **쓸 수 있는 답을 받지 못했다** — 요청자 입력 문제가 아니다.

    라우터는 이것을 502 로 매핑한다. 입력 형식 오류(400)와 같은 타입이면 사용자가
    "연결 실패 (ConnectTimeout)" 를 400 과 함께 보고 자기 입력을 고치려 한다.
    `ValueError` 를 상속하므로 이 타입을 모르는 `except ValueError` 도 그대로 동작한다.
    """


class ProblemNotFoundError(LookupError):
    """형식은 맞지만 그 사이트에 없는 문제다. Codeforces 뷰어와 예제는 본문을 볼 수 없는 문제(PDF, 로그인)에도 던진다.

    다시 시도해도 성공하지 않으므로 502 로 내지 않는다(뷰어·예제·채점은 404, 번호 찾기와 Codeforces 리뷰는 400).
    """
