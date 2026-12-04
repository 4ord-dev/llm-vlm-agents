"""The agent works against any OpenAI-compatible backend, here a fake local one."""

import json
from pathlib import Path

import pytest
from fake_openai import MODEL, fake_server, reply, tool_call
from openai import APIStatusError

from agent_project.agent import run_agent
from agent_project.connection import check_connection
from agent_project.consts import (
    CAPABILITY_NO,
    NO_TOOLS_MESSAGE,
    NO_VISION_NOTICE,
    PROVIDER_LOCAL,
    STATUS_UNSUPPORTED,
    STOP_COMPLETED,
    STOP_MAX_TIME,
    STOP_MAX_TOKENS,
    TOOL_INSPECT_IMAGE,
    TOOL_READ_FILE,
)
from agent_project.llm import MockClient, ModelProfile
from agent_project.settings import client_from_settings, load_settings


def _local_settings(tmp_path: Path, base: str):
    settings = load_settings(env_path=tmp_path / "none.env", project_root=tmp_path)
    settings.provider = PROVIDER_LOCAL
    settings.local_base = base
    settings.local_model = MODEL
    return settings


def _mock_call(call_id: str, name: str, path: str) -> dict:
    return {"id": call_id, "name": name, "arguments": json.dumps({"path": path})}


def test_local_turn_with_tool_call(tmp_path: Path, store) -> None:
    args = json.dumps({"path": "/data/inbox.md"})
    with fake_server(
        [
            reply(tool_calls=[tool_call(TOOL_READ_FILE, args)]),
            reply("It is the printer."),
        ]
    ) as (base, received):
        client = client_from_settings(_local_settings(tmp_path, base))
        result = run_agent("Where is the printer?", client, store)
    assert result.stop_reason == STOP_COMPLETED
    assert result.answer == "It is the printer."
    assert "/data/inbox.md" in result.cited_paths
    assert received[0]["temperature"] == 0
    assert result.total_tokens == 30


def test_dict_arguments_and_missing_id(tmp_path: Path, store) -> None:
    call = tool_call(TOOL_READ_FILE, {"path": "/data/inbox.md"}, call_id=None)
    with fake_server([reply(tool_calls=[call]), reply("done")]) as (base, received):
        client = client_from_settings(_local_settings(tmp_path, base))
        result = run_agent("read", client, store)
    assert result.stop_reason == STOP_COMPLETED
    assistant = received[1]["messages"][-2]
    sent = assistant["tool_calls"][0]
    assert sent["id"] == "call_0"
    assert json.loads(sent["function"]["arguments"]) == {"path": "/data/inbox.md"}


def test_empty_reply_is_retried_once(tmp_path: Path, store) -> None:
    with fake_server([reply(None), reply("second try")]) as (base, received):
        client = client_from_settings(_local_settings(tmp_path, base))
        result = run_agent("hi", client, store)
    assert result.answer == "second try"
    assert len(received) == 2
    assert result.total_tokens == 30


def test_server_error_surfaces(tmp_path: Path, store) -> None:
    failing = [(500, {"error": "boom"})] * 3
    with fake_server(failing) as (base, _received):
        client = client_from_settings(_local_settings(tmp_path, base))
        with pytest.raises(APIStatusError):
            run_agent("hi", client, store)


def test_connection_ok_and_missing_model(tmp_path: Path) -> None:
    with fake_server([], models=[MODEL]) as (base, _):
        ok, message, models = check_connection(_local_settings(tmp_path, base))
    assert ok and models == [MODEL] and "available" in message
    with fake_server([], models=["other"]) as (base, _):
        ok, message, _models = check_connection(_local_settings(tmp_path, base))
    assert ok and "not listed" in message


def test_connection_failures_never_leak_key(tmp_path: Path) -> None:
    settings = _local_settings(tmp_path, "http://127.0.0.1:1/v1")
    settings.local_key = "sk-secret-value"
    ok, message, _ = check_connection(settings)
    assert not ok and "sk-secret-value" not in message
    with fake_server([], models_status=401) as (base, _):
        settings = _local_settings(tmp_path, base)
        settings.local_key = "sk-secret-value"
        ok, message, _ = check_connection(settings)
    assert not ok and "key" in message and "sk-secret-value" not in message


def test_token_budget_stops_run(store) -> None:
    usage = {"prompt_tokens": 600, "completion_tokens": 0}
    call = _mock_call("1", TOOL_READ_FILE, "/data/inbox.md")
    other = _mock_call("2", TOOL_READ_FILE, "/data/x.md")
    client = MockClient(
        [
            {"text": "", "tool_calls": [call], "usage": usage},
            {"text": "", "tool_calls": [other], "usage": usage},
        ]
    )
    result = run_agent("go", client, store, max_tokens=1000)
    assert result.stop_reason == STOP_MAX_TOKENS
    assert result.steps == 2


def test_time_budget_stops_run(store) -> None:
    result = run_agent("go", MockClient([]), store, max_seconds=0)
    assert result.stop_reason == STOP_MAX_TIME
    assert result.steps == 0


class _Profiled(MockClient):
    def __init__(self, responses, profile: ModelProfile) -> None:
        super().__init__(responses)
        self.profile = profile


def test_no_vision_degrades_with_notice(store) -> None:
    call = _mock_call("1", TOOL_INSPECT_IMAGE, "/data/screen.png")
    client = _Profiled(
        [
            {"text": "", "tool_calls": [call]},
            {"text": "I could not look at it."},
        ],
        ModelProfile(supports_vision=False),
    )
    messages: list = []
    result = run_agent("what is on the screen?", client, store, messages=messages)
    assert result.answer.startswith(NO_VISION_NOTICE)
    tool_message = next(m for m in messages if m["role"] == "tool")
    assert STATUS_UNSUPPORTED in tool_message["content"]
    assert not any(
        isinstance(m["content"], list) for m in messages if m["role"] == "user"
    )


def test_attached_images_are_not_sent_without_vision(store) -> None:
    client = _Profiled([{"text": "ok"}], ModelProfile(supports_vision=False))
    messages: list = []
    result = run_agent(
        "look", client, store, attached_images=["/data/screen.png"], messages=messages
    )
    assert result.answer.startswith(NO_VISION_NOTICE)
    assert isinstance(messages[1]["content"], str)


def test_no_tools_gives_clear_error(store) -> None:
    client = _Profiled([], ModelProfile(supports_tools=False))
    with pytest.raises(ValueError, match="tool calling"):
        run_agent("hi", client, store)
    assert "tool calling" in NO_TOOLS_MESSAGE


def test_settings_capability_and_limits(tmp_path: Path) -> None:
    env = tmp_path / ".env"
    env.write_text(
        "MODEL_TIMEOUT_S=240\nMODEL_MAX_TOKENS=2048\nMODEL_SUPPORTS_VISION=no\n",
        encoding="utf-8",
    )
    settings = load_settings(env_path=env, project_root=tmp_path)
    settings.provider = PROVIDER_LOCAL
    settings.local_model = MODEL
    client = client_from_settings(settings)
    assert settings.supports_vision == CAPABILITY_NO
    assert client.profile.supports_vision is False
    assert client.profile.supports_tools is True
    assert client.max_tokens == 2048
    assert client.client.timeout == 240
