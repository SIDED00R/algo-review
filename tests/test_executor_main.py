"""실행기가 컨테이너 안에서 온 요청을 거절하는지(ARCHITECTURE.md 보안 경계 11번).

제출 코드가 실행기에 직접 요청하면 IAM 을 거치지 않고, 자신의 실행이 끝난 뒤 돌 실행을 예약할 수 있다.
"""

import errno
import socket
import types

from fastapi.testclient import TestClient

from executor import main

_BODY = {"code": "print('ran')", "language": "Python 3"}


class _PortsExhaustedSocket(socket.socket):
    """임시 포트가 다 찬 컨테이너의 소켓 대역."""

    def bind(self, address):
        raise OSError(errno.EADDRINUSE, "Address already in use")


def test_run_from_own_address_is_refused():
    response = TestClient(main.application, client=("127.0.0.1", 50000)).post("/run", json=_BODY)

    assert response.status_code == 403


def test_run_from_own_address_while_ports_are_exhausted_is_refused(monkeypatch):
    exhausted = types.SimpleNamespace(
        socket=_PortsExhaustedSocket, AF_INET=socket.AF_INET, SOCK_STREAM=socket.SOCK_STREAM
    )
    monkeypatch.setattr(main, "socket", exhausted)

    response = TestClient(main.application, client=("127.0.0.1", 50000)).post("/run", json=_BODY)

    assert response.status_code == 403


def test_run_from_other_address_executes_code():
    response = TestClient(main.application, client=("203.0.113.5", 50000)).post("/run", json=_BODY)

    assert response.json()["stdout"].strip() == "ran"
