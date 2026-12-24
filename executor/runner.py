"""제출 코드를 자식 프로세스로 실행한다.

실행 전용 서비스(`executor/main.py`)가 쓴다. 앱 모듈을 import 하지 않는다 — 실행 서비스
이미지에는 앱 코드가 들어가지 않는다.
"""

import os
import signal
import subprocess
import sys
import tempfile
import threading
import time

if os.name == "posix":
    import resource

MAX_CODE_LENGTH = 50_000
# stdin 은 파이프 버퍼(리눅스 기본 64KB)보다 클 수 있어 별도 스레드로 쓴다. 상한은 그와
# 무관하게 메모리를 묶기 위한 것이다.
_MAX_STDIN_BYTES = 64 * 1024
# 스트림당 상한. 넘는 바이트는 읽어서 버린다 — 파이프를 계속 비워야 자식이 write 에서
# 막히지 않으면서도 버퍼가 이 크기를 넘지 않는다.
_MAX_OUTPUT_BYTES = 64 * 1024
MAX_TIMEOUT_SECONDS = 10
_COMPILE_TIMEOUT_SECONDS = int(os.getenv("COMPILE_TIMEOUT_SECONDS", "30"))

# 툴체인 경로는 실행기 이미지(executor/Dockerfile)가 정한다. Go 는 `go` 명령을 거치지 않는다 — `go` 는
# 상위 디렉터리의 go.mod·go.work 와 $HOME 의 환경 파일을 읽는데, 둘 다 앞선 요청의 제출 코드가 남길 수 있다.
_GO_COMPILE_PATH = "/opt/go/pkg/tool/linux_amd64/compile"
_GO_LINK_PATH = "/opt/go/pkg/tool/linux_amd64/link"
_GO_IMPORT_CONFIG_PATH = "/opt/go-std/importcfg"
# rustup 래퍼가 아닌 rustc 바이너리다 — 래퍼는 상위 디렉터리(/tmp)의 rust-toolchain.toml 을 따른다.
_RUSTC_PATH = "/opt/rust/bin/rustc"

# 자식에게 넘길 환경변수 화이트리스트. 이 필터가 있어야 어떤 호스트에서 돌든 부모 프로세스의
# 환경이 제출 코드로 새지 않는다.
_SAFE_ENVIRONMENT_KEYS = {"PATH", "HOME", "TEMP", "TMP", "TMPDIR", "SYSTEMROOT", "SYSTEMDRIVE", "LANG", "LC_ALL"}

_TRUNCATED_NOTICE = f"\n[출력이 {_MAX_OUTPUT_BYTES // 1024}KB 에서 잘렸습니다]"


class UnsupportedLanguageError(ValueError):
    """호출부가 400 으로 바꿀 수 있도록 언어 오류만 따로 구분한다."""


def _build_safe_environment() -> dict:
    """subprocess 에 넘길 환경변수. 허용 목록에 있는 것만 남긴다."""
    return {key: value for key, value in os.environ.items() if key in _SAFE_ENVIRONMENT_KEYS}


def _spawn(command: list[str], cwd: str) -> subprocess.Popen:
    # 새 세션으로 띄워 프로세스 그룹째 죽일 수 있게 한다 — 제출 코드가 남긴 자식까지 죽여야 한다.
    # preexec_fn 은 멀티스레드에서 fork 후 exec 전 deadlock 위험이 있어 쓰지 않는다.
    extra = {"start_new_session": True} if os.name == "posix" else {}
    return subprocess.Popen(
        command,
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        cwd=cwd,
        env=_build_safe_environment(),
        **extra,
    )


def _kill_tree(process: subprocess.Popen, process_group_id: int | None) -> None:
    """자식이 이미 끝났어도 호출한다 — 손자가 남아 파이프를 붙잡고 있을 수 있다.

    process_group_id 를 인자로 받는 이유: `wait()` 로 자식이 회수된 뒤에는 `os.getpgid(process.pid)` 가
    ProcessLookupError 를 던져 손자를 죽일 수 없다. 그룹에 멤버가 남아 있는 한 커널은 그
    번호를 다른 프로세스에 재사용하지 않으므로, 처음에 확보한 값을 그대로 쓴다.
    """
    if process_group_id is not None:
        try:
            os.killpg(process_group_id, signal.SIGKILL)
        except (ProcessLookupError, PermissionError, OSError):
            # 남은 프로세스가 없거나(ProcessLookupError), 남았어도 uid 가 달라 죽일 권한이 없다(PermissionError).
            pass
        return
    # 윈도우(로컬 개발)에는 프로세스 그룹 종료가 없다 — 직접 자식만 죽는다.
    try:
        process.kill()
    except OSError:
        # 윈도우가 살아 있는 자식의 종료를 거부했다. 끝난 자식이면 kill() 은 예외를 내지 않는다.
        # 호출부의 wait() 는 자식이 스스로 끝날 때까지 기다린다.
        pass


def _kill_leftovers() -> None:
    """제출 코드가 프로세스 그룹 밖에 남긴 프로세스까지 모두 죽이고 회수한다.

    실행기가 PID 1 인 컨테이너에는 실행기와 제출 코드의 프로세스뿐이다. 그 밖(로컬, CI)에서는 무관한
    프로세스까지 죽이게 되므로 아무것도 하지 않는다. 직접 자식까지 회수하므로 종료 코드가 필요하면
    먼저 `wait()` 로 받아 둔다.
    """
    if os.getpid() != 1:
        return
    while True:
        try:
            os.kill(-1, signal.SIGKILL)  # 자신과 PID 1 은 대상에서 빠진다
        except ProcessLookupError:
            pass  # 죽일 것이 없다. 회수할 것은 남았을 수 있다
        try:
            os.waitpid(-1, 0)
            # 이미 끝난 것은 이어서 회수한다. 하나마다 다시 죽이면 남은 수의 제곱으로 느려진다.
            while os.waitpid(-1, os.WNOHANG)[0]:
                pass
        except ChildProcessError:
            return


def _read_limits() -> list[tuple[int, int]]:
    if os.name != "posix":
        return []
    return [resource.getrlimit(getattr(resource, name)) for name in dir(resource) if name.startswith("RLIMIT_")]


_INITIAL_LIMITS = _read_limits()


def _are_limits_changed() -> bool:
    """제출 코드가 실행기의 자원 상한을 바꿨는지. 다음 실행이 그 상한을 물려받는다."""
    return os.getpid() == 1 and _read_limits() != _INITIAL_LIMITS


def _pump(stream, sink: bytearray, truncated: list) -> None:
    try:
        while True:
            chunk = stream.read1(8192)
            if not chunk:
                break
            room = _MAX_OUTPUT_BYTES - len(sink)
            if room > 0:
                if len(chunk) > room:
                    truncated[0] = True
                sink += chunk[:room]
            else:
                truncated[0] = True
    except (ValueError, OSError):
        # kill 이후 닫힌 파이프. 읽던 것까지가 결과다.
        pass
    finally:
        _close(stream)


def _feed(stream, data: bytes) -> None:
    try:
        stream.write(data)
        stream.flush()
    except (BrokenPipeError, ValueError, OSError):
        # 자식이 입력을 다 읽지 않고 끝났거나 stdin 을 닫았다 — 정상적인 제출 코드에서도 흔하다.
        pass
    finally:
        _close(stream)


def _close(stream) -> None:
    try:
        stream.close()
    except (ValueError, OSError):
        pass  # 상대가 먼저 닫은 파이프다. 남은 입력은 버려도 된다


def _decode(buffer: bytearray, truncated: bool) -> str:
    # 개행을 LF 로 통일한다 — 윈도우 로컬에서 자식이 내는 CRLF 가 그대로 나가면 프론트의
    # 예제 출력 비교가 어긋난다(파이프를 바이트로 읽으므로 자동 변환이 없다).
    text = buffer.decode("utf-8", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    return text + _TRUNCATED_NOTICE if truncated else text


def _execute(command: list[str], stdin: bytes, timeout_seconds: int, cwd: str) -> dict:
    """출력 상한·프로세스 그룹 종료를 건 실행. 시간 초과면 exit_code -1."""
    process = _spawn(command, cwd)
    try:
        # start_new_session 이라 자식이 그룹 리더이고 그룹 id 는 자식의 pid 와 같다.
        # 회수 전에 확보해 둔다 — 회수 뒤에는 pid 로 그룹을 되찾을 수 없다.
        process_group_id = process.pid if os.name == "posix" else None
        stdout_buffer, stderr_buffer = bytearray(), bytearray()
        stdout_truncated, stderr_truncated = [False], [False]
        workers = [
            threading.Thread(target=_pump, args=(process.stdout, stdout_buffer, stdout_truncated), daemon=True),
            threading.Thread(target=_pump, args=(process.stderr, stderr_buffer, stderr_truncated), daemon=True),
            threading.Thread(target=_feed, args=(process.stdin, stdin), daemon=True),
        ]
        for worker in workers:
            worker.start()
        timed_out = False
        try:
            process.wait(timeout=timeout_seconds)
        except subprocess.TimeoutExpired:
            timed_out = True
        # 그룹을 먼저 죽여야 파이프가 닫히고 pump 스레드가 끝난다.
        _kill_tree(process, process_group_id)
        exit_code = process.wait()
    finally:
        # 예외가 나도 임시 폴더를 지우기 전에 죽인다. 살아서 파일을 계속 만들면 삭제가 끝나지 않는다.
        _kill_leftovers()
    for worker in workers:
        worker.join(timeout=1)
    if timed_out:
        return {"stdout": "", "stderr": f"[시간 초과 - {timeout_seconds}초]", "exit_code": -1}
    return {
        "stdout": _decode(stdout_buffer, stdout_truncated[0]),
        "stderr": _decode(stderr_buffer, stderr_truncated[0]),
        "exit_code": exit_code,
    }


def _run_python(code: str, stdin: bytes, timeout_seconds: int) -> dict:
    # -I 는 PYTHON* 환경변수를 전부 무시하고(-E) 사용자 site·스크립트 디렉터리를 sys.path 에서 뺀다.
    # 그래서 UTF-8·무버퍼는 환경변수가 아니라 커맨드라인 플래그로 준다.
    # cwd 는 임시 디렉터리다 — 제출 코드가 만드는 파일과 상대 경로 접근이 여기 갇힌다.
    try:
        with tempfile.TemporaryDirectory() as temporary_directory:
            return _execute(
                [sys.executable, "-I", "-X", "utf8=1", "-u", "-c", code], stdin, timeout_seconds, temporary_directory
            )
    except FileNotFoundError:
        return {"stdout": "", "stderr": "[Python 실행 환경을 찾을 수 없습니다]", "exit_code": -1}


def _run_cpp(code: str, stdin: bytes, timeout_seconds: int, compile_timeout_seconds: int) -> dict:
    with tempfile.TemporaryDirectory() as temporary_directory:
        source_path = os.path.join(temporary_directory, "sol.cpp")
        executable_path = os.path.join(temporary_directory, "sol.exe" if os.name == "nt" else "sol")
        with open(source_path, "w", encoding="utf-8") as file:
            file.write(code)
        failure = _compile(
            ["g++", "-O2", "-std=c++17", "-o", executable_path, source_path],
            temporary_directory,
            compile_timeout_seconds,
            "[g++ 컴파일러를 찾을 수 없습니다]",
        )
        if failure:
            return failure
        return _execute([executable_path], stdin, timeout_seconds, temporary_directory)


def _run_go(code: str, stdin: bytes, timeout_seconds: int, compile_timeout_seconds: int) -> dict:
    missing_message = "[Go 컴파일러를 찾을 수 없습니다]"
    with tempfile.TemporaryDirectory() as temporary_directory:
        with open(os.path.join(temporary_directory, "main.go"), "w", encoding="utf-8") as file:
            file.write(code)
        # 컴파일과 링크가 컴파일 시간 상한 하나를 나눠 쓴다 — 단계마다 상한을 다시 주면 앱이 기다리는
        # 시간(routes/execute.py: 실행 상한 + 60초)을 넘을 수 있다.
        deadline = time.monotonic() + compile_timeout_seconds
        failure = _compile(
            [
                _GO_COMPILE_PATH,
                "-p",
                "main",
                "-complete",
                "-importcfg",
                _GO_IMPORT_CONFIG_PATH,
                "-pack",
                "-o",
                "main.a",
                "main.go",
            ],
            temporary_directory,
            compile_timeout_seconds,
            missing_message,
        )
        if failure:
            return failure
        failure = _compile(
            [_GO_LINK_PATH, "-importcfg", _GO_IMPORT_CONFIG_PATH, "-o", "sol", "main.a"],
            temporary_directory,
            max(1, int(deadline - time.monotonic())),
            missing_message,
        )
        if failure:
            return failure
        return _execute([os.path.join(temporary_directory, "sol")], stdin, timeout_seconds, temporary_directory)


def _run_rust(code: str, stdin: bytes, timeout_seconds: int, compile_timeout_seconds: int) -> dict:
    with tempfile.TemporaryDirectory() as temporary_directory:
        with open(os.path.join(temporary_directory, "main.rs"), "w", encoding="utf-8") as file:
            file.write(code)
        # --crate-type bin 은 소스의 #![crate_type = "lib"] 를 무시하게 한다 — 없으면 실행할 수 없는
        # 라이브러리가 sol 로 나와 실행 단계에서 예외(500)가 난다.
        failure = _compile(
            [_RUSTC_PATH, "--crate-type", "bin", "--edition", "2021", "-O", "-o", "sol", "main.rs"],
            temporary_directory,
            compile_timeout_seconds,
            "[rustc 컴파일러를 찾을 수 없습니다]",
        )
        if failure:
            return failure
        return _execute([os.path.join(temporary_directory, "sol")], stdin, timeout_seconds, temporary_directory)


def _compile(command: list[str], directory: str, compile_timeout_seconds: int, missing_message: str) -> dict | None:
    """컴파일 단계 하나. 성공하면 None, 실패하면 그대로 응답할 결과 dict."""
    try:
        process = _spawn(command, directory)
    except FileNotFoundError:
        return {"stdout": "", "stderr": missing_message, "exit_code": -1}
    # 컴파일러가 하위 도구(g++ 의 cc1plus/as/ld, rustc 의 cc/ld)를 자식으로 띄우므로 타임아웃 시 그룹째 죽여야 한다.
    process_group_id = process.pid if os.name == "posix" else None
    _close(process.stdin)  # 컴파일은 입력을 읽지 않는다
    stdout_buffer, stderr_buffer = bytearray(), bytearray()
    stdout_truncated, stderr_truncated = [False], [False]
    workers = [
        threading.Thread(target=_pump, args=(process.stdout, stdout_buffer, stdout_truncated), daemon=True),
        threading.Thread(target=_pump, args=(process.stderr, stderr_buffer, stderr_truncated), daemon=True),
    ]
    for worker in workers:
        worker.start()
    try:
        process.wait(timeout=compile_timeout_seconds)
    except subprocess.TimeoutExpired:
        # 컴파일도 실행과 같이 시간 초과를 잡는다. 잡지 않으면 과도한 템플릿 재귀 등으로
        # 컴파일이 길어질 때 예외가 라우터를 탈출해 원인 불명 500 이 된다.
        _kill_tree(process, process_group_id)
        process.wait()
        for worker in workers:
            worker.join(timeout=1)
        return {"stdout": "", "stderr": f"[컴파일 시간 초과 - {compile_timeout_seconds}초]", "exit_code": -1}
    return_code = process.wait()
    for worker in workers:
        worker.join(timeout=1)
    if return_code != 0:
        # stage 는 프런트가 컴파일 실패를 런타임 오류와 구분해 표시하는 데 쓴다 — 컴파일러의 종료 코드는
        # 제출 프로그램의 종료 코드와 같은 자리에 실린다. Go 컴파일러는 오류를 stdout 에 쓰므로 둘을 합친다.
        return {
            "stdout": "",
            "stderr": _decode(stdout_buffer, stdout_truncated[0]) + _decode(stderr_buffer, stderr_truncated[0]),
            "exit_code": return_code,
            "stage": "compile",
        }
    return None


def run_code(language: str, code: str, stdin: str = "", timeout_seconds: int = 5) -> dict:
    """언어별 실행. 상한(타임아웃·stdin 크기)은 여기서 강제한다 — 호출부를 믿지 않는다."""
    if _are_limits_changed():
        # uvicorn 은 종료 신호를 받은 뒤에도 잠깐 요청을 더 받는다. 틀린 결과를 주느니 실패한다.
        raise RuntimeError("자원 상한이 바뀌어 종료 중인 실행기입니다.")
    bounded_timeout_seconds = max(1, min(int(timeout_seconds), MAX_TIMEOUT_SECONDS))
    payload = stdin.encode("utf-8")[:_MAX_STDIN_BYTES]
    normalized_language = language.lower()
    start = time.time()
    try:
        if "python" in normalized_language or "pypy" in normalized_language:
            result = _run_python(code, payload, bounded_timeout_seconds)
        elif "c++" in normalized_language or "cpp" in normalized_language or "gnu" in normalized_language:
            result = _run_cpp(code, payload, bounded_timeout_seconds, _COMPILE_TIMEOUT_SECONDS)
        # 둘은 정확히 맞는 이름만 받는다 — 부분 문자열로 보면 "go" 가 django·mongo 같은 이름에도 걸린다.
        elif normalized_language in ("golang", "go"):
            result = _run_go(code, payload, bounded_timeout_seconds, _COMPILE_TIMEOUT_SECONDS)
        elif normalized_language == "rust":
            result = _run_rust(code, payload, bounded_timeout_seconds, _COMPILE_TIMEOUT_SECONDS)
        else:
            raise UnsupportedLanguageError(f"지원하지 않는 언어: {language}")
    finally:
        # 컴파일 단계에서 예외가 나면 컴파일러가 남는다.
        _kill_leftovers()
        if _are_limits_changed():
            # 낮아진 하드 상한은 권한 없이 되돌릴 수 없다. uvicorn 이 이 응답을 보내고 끝나면
            # Cloud Run 이 새 인스턴스를 띄운다.
            os.kill(1, signal.SIGTERM)
    result["elapsed_milliseconds"] = int((time.time() - start) * 1000)
    return result
