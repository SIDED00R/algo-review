"""ExecuteRequest 의 입력 상한 — ARCHITECTURE.md 보안 경계 6번.

timeout 은 거부가 아니라 clamp 다 — 상한을 넘겨 보내도 10 초로 돈다.
"""

import pytest
from pydantic import ValidationError

from routes.api_schemas import ExecuteRequest

_BASE = {"code": "print(1)", "language": "Python 3", "stdin": ""}


def test_execute_request_code_over_limit_raises():
    with pytest.raises(ValidationError):
        ExecuteRequest(**{**_BASE, "code": "x" * 50_001})


def test_execute_request_stdin_over_limit_raises():
    with pytest.raises(ValidationError):
        ExecuteRequest(**{**_BASE, "stdin": "y" * 10_001})


def test_execute_request_timeout_over_max_clamps_to_max():
    assert ExecuteRequest(**{**_BASE, "timeout_seconds": 11}).timeout_seconds == 10
