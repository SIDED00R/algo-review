"""Claude 구독 원샷 호출 — CLI 에 도구를 주지 않는 옵션과, 쓸 수 없는 답을 ClaudeUnavailableError 로 가르는 것(CLI 를 띄우지 않는다)."""

import anyio
import pytest
from claude_agent_sdk import AssistantMessage, CLIConnectionError, ResultMessage

from llm import claude_client
from llm.claude_client import ClaudeUnavailableError


def _build_result(text="답", *, is_error=False, stop_reason="end_turn", status=None):
    return ResultMessage(
        subtype="success",
        duration_ms=1,
        duration_api_ms=1,
        is_error=is_error,
        num_turns=1,
        session_id="s",
        stop_reason=stop_reason,
        result=text,
        api_error_status=status,
    )


def _build_fake_query(messages, calls=None):
    """SDK query 대역(Claude 구독 호출 경계). calls 에는 넘겨받은 (prompt, options) 를 남긴다."""

    async def _yield_messages(*, prompt, options):
        if calls is not None:
            calls.append((prompt, options))
        for message in messages:
            yield message

    return _yield_messages


@pytest.fixture(autouse=True)
def configured(monkeypatch):
    monkeypatch.setattr(claude_client.settings, "claude_code_oauth_token", "tok")


@pytest.fixture
def sent_options(monkeypatch):
    """complete() 가 SDK query 에 넘긴 옵션."""
    calls = []
    monkeypatch.setattr(claude_client, "query", _build_fake_query([_build_result()], calls))
    claude_client.complete("시스템", "질문")
    return calls[0][1]


def test_complete_sdk_options_send_prompt_verbatim(sent_options):
    """꺼지면 외부 문제 본문 속 `@<경로>` 가 컨테이너의 파일 내용으로 펼쳐져 Claude 에 실려 간다."""
    assert sent_options.verbatim_prompts is True


@pytest.fixture
def cli_command(monkeypatch):
    """SDK 가 띄우려던 CLI 명령. 프로세스 실행 경계에서 막아 실제로 띄우지 않는다."""
    commands = []

    async def refuse_to_spawn(command, **_):
        commands.append(command)
        raise OSError("CLI 를 띄우지 않는다")

    monkeypatch.setattr(anyio, "open_process", refuse_to_spawn)
    with pytest.raises(CLIConnectionError):
        claude_client.complete("시스템", "질문")
    return commands[0]


def _get_flag_value(command: list[str], flag: str) -> str:
    """CLI 인자에서 flag 의 값. SDK 버전에 따라 `--flag=값` 한 인자이거나 `--flag 값` 두 인자다."""
    for index, argument in enumerate(command):
        if argument.startswith(flag + "="):
            return argument[len(flag) + 1 :]
        if argument == flag:
            return command[index + 1]
    raise AssertionError(f"{flag} 가 CLI 인자에 없다")


def test_complete_sdk_options_become_cli_flags_without_tools(cli_command):
    """SDK 가 `tools=[]` 를 CLI 인자로 옮기는 방식이 바뀌면(예: 빈 목록을 생략) 도구가 기본값으로 돌아온다."""
    assert _get_flag_value(cli_command, "--tools") == ""
    assert _get_flag_value(cli_command, "--setting-sources") == ""
    assert "--strict-mcp-config" in cli_command


@pytest.mark.parametrize(
    "messages",
    [
        pytest.param(
            [AssistantMessage(content=[], model="m", error="rate_limit"), _build_result()], id="assistant-error"
        ),
        pytest.param([_build_result(is_error=True, status=429)], id="result-error"),
        pytest.param([_build_result(stop_reason="max_tokens")], id="truncated"),
    ],
)
def test_complete_unusable_sdk_answer_raises_claude_unavailable(monkeypatch, messages):
    monkeypatch.setattr(claude_client, "query", _build_fake_query(messages))
    with pytest.raises(ClaudeUnavailableError):
        claude_client.complete("sys", "user")
