"""실행기의 자원 상한.

실행이 공개 서비스로 열리면 "제출 코드가 정상적일 것" 이라는 가정이 사라진다. 무한
출력·무한 루프·남는 손자 프로세스는 인스턴스를 통째로 묶어버리므로 실측으로 고정한다.
"""

import io
import os
import pathlib
import signal
import subprocess
import tempfile
import time

import pytest

from executor import runner
from executor.runner import run_code


def test_run_code_stdout_one_byte_over_cap_keeps_only_cap_bytes():
    result = run_code("Python 3", "import sys; sys.stdout.write('x' * 65537)", "", 5)

    assert result["stdout"].count("x") == 65_536


def test_run_code_infinite_loop_returns_timeout_exit_code():
    result = run_code("Python 3", "while True: pass", "", 1)

    assert result["exit_code"] == -1
    assert result["stdout"] == ""


@pytest.mark.skipif(os.name != "posix", reason="프로세스 그룹 종료는 POSIX 경로다")
def test_run_code_orphaned_grandchild_is_killed_with_the_group():
    """자식이 손자를 남기고 먼저 끝나도 손자가 살아남으면 안 된다.

    직접 자식만 kill 하면 손자는 인스턴스 수명 동안 CPU 를 계속 쓴다 — 공개 엔드포인트에서는
    그 자체가 남용 경로다.
    """
    marker = pathlib.Path(tempfile.mkdtemp()) / "grandchild-was-alive"
    code = (
        "import subprocess, sys\n"
        f"subprocess.Popen([sys.executable, '-c', \"import time, pathlib; time.sleep(2);\"\n"
        f"                  \"pathlib.Path({str(marker)!r}).write_text('alive')\"])\n"
        "print('parent done')\n"
    )

    result = run_code("Python 3", code, "", 5)
    assert result["stdout"].strip() == "parent done", result["stderr"]

    time.sleep(3)
    assert not marker.exists(), "손자 프로세스가 살아남아 파일을 남겼다"


@pytest.fixture
def kills_as_container_init(monkeypatch):
    """실행기가 PID 1 인 것처럼 꾸미고, 진짜로 죽이는 대신 받은 인자를 모은다."""
    killed = []
    # kill 을 먼저 바꾼다. PID 1 인 척하는 동안 진짜 kill(-1) 이 불리면 테스트를 돌리는 컴퓨터의 프로세스가 죽는다.
    monkeypatch.setattr(runner.os, "kill", lambda pid, signal_number: killed.append((pid, signal_number)))
    monkeypatch.setattr(runner.os, "getpid", lambda: 1)
    return killed


@pytest.mark.skipif(os.name != "posix", reason="모든 프로세스 종료는 POSIX 경로다")
def test_run_code_as_container_init_kills_every_other_process(kills_as_container_init):
    """제출 코드가 새 세션으로 띄운 프로세스는 그룹 종료를 피해 다음 요청의 실행을 바꿀 수 있다."""
    result = run_code("Python 3", "print('done')", "", 5)

    assert result["stdout"].strip() == "done"
    assert set(kills_as_container_init) == {(-1, signal.SIGKILL)}


@pytest.mark.skipif(os.name != "posix", reason="모든 프로세스 종료는 POSIX 경로다")
def test_run_code_worker_thread_fails_to_start_kills_before_removing_temporary_directory(
    monkeypatch, kills_as_container_init, tmp_path
):
    """제출 코드가 살아서 파일을 계속 만들면 임시 폴더 삭제가 끝나지 않아 종료에 닿지 못한다."""
    temporary_root = tmp_path / "executor"
    temporary_root.mkdir()
    directories_at_kill = []
    record_kill = runner.os.kill

    def kill(pid, signal_number):
        directories_at_kill.append(os.listdir(temporary_root))
        record_kill(pid, signal_number)

    def fail_to_start(thread):
        raise RuntimeError("can't start new thread")

    monkeypatch.setattr(runner.tempfile, "tempdir", str(temporary_root))
    monkeypatch.setattr(runner.os, "kill", kill)
    monkeypatch.setattr(runner.threading.Thread, "start", fail_to_start)

    with pytest.raises(RuntimeError):
        run_code("Python 3", "print('done')", "", 5)

    assert set(kills_as_container_init) == {(-1, signal.SIGKILL)}
    assert len(directories_at_kill[0]) == 1


@pytest.mark.skipif(os.name != "posix", reason="자원 상한은 POSIX 에만 있다")
def test_run_code_changed_limits_stops_the_container_and_refuses_next_run(monkeypatch, kills_as_container_init):
    """제출 코드가 실행기의 CPU 상한을 낮추면 다음 요청의 정답 코드가 중간에 죽는다."""
    run_python = runner._run_python

    def run_python_then_change_limits(*arguments):
        result = run_python(*arguments)
        monkeypatch.setattr(runner, "_INITIAL_LIMITS", [])
        return result

    monkeypatch.setattr(runner, "_run_python", run_python_then_change_limits)

    result = run_code("Python 3", "print('done')", "", 5)

    assert result["stdout"].strip() == "done"
    assert kills_as_container_init[-1] == (1, signal.SIGTERM)
    with pytest.raises(RuntimeError):
        run_code("Python 3", "print('done')", "", 5)


class _HangingCompiler:
    """subprocess.Popen 대역. 첫 wait 에서 시간 초과를 내는 g++ 다."""

    def __init__(self, *args, **kwargs):
        self.pid = 999999
        self.stdin = io.BytesIO()
        self.stdout = io.BytesIO(b"")
        self.stderr = io.BytesIO(b"")
        self._wait_count = 0

    def wait(self, timeout=None):
        self._wait_count += 1
        if self._wait_count == 1:
            raise subprocess.TimeoutExpired(cmd="g++", timeout=timeout)
        return -9

    def kill(self):
        pass


@pytest.mark.skipif(os.name != "posix", reason="프로세스 그룹 종료는 POSIX 경로다")
def test_run_code_cpp_compile_timeout_kills_compiler_process_group(monkeypatch):
    """g++ 는 cc1plus·as·ld 를 자식으로 띄운다 — 시간 초과면 그룹째 죽인다."""
    killed = []
    monkeypatch.setattr(runner.subprocess, "Popen", _HangingCompiler)
    monkeypatch.setattr(
        runner.os,
        "killpg",
        lambda process_group_id, signal_number: killed.append((process_group_id, signal_number)),
    )

    result = run_code("GNU C++17", "int main(){}", "", 5)

    assert result["exit_code"] == -1
    assert killed == [(999999, signal.SIGKILL)]
