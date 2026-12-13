"""코드 실행 격리.

환경변수 필터만으로는 부족하다. cwd 를 지정하지 않으면 자식이 서버의 작업 디렉터리를
상속해 sys.path[0] 가 리포 루트가 되고, 제출 코드가 `import config` 로 .env 를 읽는다
(config 의 env_file 은 CWD 상대 경로다). 환경변수 필터·cwd 격리·-I 를 함께 고정한다.
"""

import os

from executor.runner import run_code
from routes import execute as execute_route


def test_run_code_python_submission_cannot_import_project_modules():
    result = run_code("Python 3", "import config; print('LEAK')", "", 5)

    assert result["exit_code"] != 0
    assert "LEAK" not in result["stdout"]


def test_run_code_python_submission_runs_outside_server_cwd():
    result = run_code("Python 3", "import os; print(os.getcwd())", "", 5)

    assert result["stdout"].strip() != os.getcwd()


def test_run_code_python_submission_cannot_read_secret_environment_variable(monkeypatch):
    monkeypatch.setenv("GITHUB_CLIENT_SECRET", "sentinel-must-not-leak")

    result = run_code("Python 3", "import os; print(os.environ.get('GITHUB_CLIENT_SECRET', ''))", "", 5)

    assert result["exit_code"] == 0
    assert "sentinel-must-not-leak" not in result["stdout"]


def test_api_execute_without_executor_url_returns_403(minimal_application, monkeypatch):
    """앱은 코드를 직접 실행하지 않는다 — EXECUTOR_URL 로 위임하거나 403 이다."""
    monkeypatch.setattr(execute_route.settings, "executor_url", None)

    response = minimal_application(execute_route.router).post(
        "/api/execute", json={"code": "print(1)", "language": "Python 3", "stdin": "", "timeout_seconds": 5}
    )

    assert response.status_code == 403
