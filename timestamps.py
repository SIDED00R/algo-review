"""저장되는 시각의 단일 규약 — 항상 UTC, 항상 오프셋을 붙인다.

프론트의 `time-format.js: parseStoredTime` 이 같은 규칙으로 읽는다.
"""

from datetime import UTC, datetime


def get_utc_now_iso() -> str:
    """저장용 현재 시각.

    ISO-8601 이라 사전순 = 시간순이 유지된다 — created_at·imported_at 은 SQL 정렬 키다.
    """
    return datetime.now(UTC).isoformat()


def convert_epoch_to_iso(seconds: int | str | None) -> str:
    """외부 서비스가 준 유닉스 시각(초)을 저장용 문자열로. 없으면 빈 문자열이다."""
    return datetime.fromtimestamp(int(seconds), UTC).isoformat() if seconds else ""


def parse_stored(value: str) -> datetime:
    """저장된 시각 문자열을 aware datetime 으로. 오프셋이 없으면 UTC 로 본다.

    오프셋 없는 옛 행을 UTC 로 보는 것은 운영 DB 에 쓴 것이 Cloud Run(UTC)뿐이어서다.
    """
    moment = datetime.fromisoformat(value)
    return moment if moment.tzinfo is not None else moment.replace(tzinfo=UTC)
