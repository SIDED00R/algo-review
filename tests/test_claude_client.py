"""Claude 구독 원샷 호출 — CLI 에 도구를 주지 않는 옵션과, 쓸 수 없는 답을 ClaudeUnavailableError 로 가르는 것(CLI 를 띄우지 않는다)."""

import pytest
from claude_agent_sdk import AssistantMessage, ResultMessage

# SDK 가 옵션을 CLI 인자로 옮기는 공개 API 가 없어 내부 transport 로 확인한다.
from claude_agent_sdk._internal.transport.subprocess_cli import SubprocessCLITransport

import claude_client
from claude_client import ClaudeUnavailableError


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


def test_complete_sdk_options_disable_tools_settings_and_mcp(sent_options):
    """도구가 하나라도 남으면 프롬프트에 실린 외부 문제 본문이 컨테이너에서 명령을 실행시킬 수 있다."""
    assert sent_options.tools == []
    assert sent_options.verbatim_prompts is True  # 없으면 본문 속 `@<경로>` 가 파일 내용으로 펼쳐진다
    assert sent_options.setting_sources == []
    assert sent_options.strict_mcp_config is True
    assert sent_options.max_turns == 1


def _get_flag_value(command: list[str], flag: str) -> str:
    """CLI 인자에서 flag 의 값. SDK 버전에 따라 `--flag=값` 한 인자이거나 `--flag 값` 두 인자다."""
    for index, argument in enumerate(command):
        if argument.startswith(flag + "="):
            return argument[len(flag) + 1 :]
        if argument == flag:
            return command[index + 1]
    raise AssertionError(f"{flag} 가 CLI 인자에 없다")


def test_complete_sdk_options_become_cli_flags_without_tools(sent_options):
    """SDK 가 `tools=[]` 를 CLI 인자로 옮기는 방식이 바뀌면(예: 빈 목록을 생략) 도구가 기본값으로 돌아온다."""
    transport = SubprocessCLITransport(prompt="x", options=sent_options)
    transport._cli_path = "claude"
    command = transport._build_command()
    assert _get_flag_value(command, "--tools") == ""
    assert _get_flag_value(command, "--setting-sources") == ""
    assert "--strict-mcp-config" in command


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
