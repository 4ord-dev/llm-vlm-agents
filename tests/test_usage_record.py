"""Each real model request becomes one usage record. The mock writes none."""

from __future__ import annotations

from fake_openai import MODEL, fake_server, reply

from agent_project.consts import AGENTIC_HOME_ENV, PROVIDER_LOCAL
from agent_project.llm import MockClient, OpenAICompatClient
from agent_project.usage_log import (
    UsageRecord,
    current_workspace,
    read_all,
    set_workspace,
    total_of,
)

WORKSPACE = "/tmp/workspace"
PROMPT_TOKENS = 10
COMPLETION_TOKENS = 5
TOTAL_TOKENS = 15


def _client(base: str, sink) -> OpenAICompatClient:
    return OpenAICompatClient(
        model=MODEL,
        api_key="test-key",
        base_url=base,
        provider=PROVIDER_LOCAL,
        usage_sink=sink,
    )


def test_a_normal_call_records_the_reply_usage() -> None:
    recorded: list[UsageRecord] = []
    set_workspace(WORKSPACE)
    with fake_server([reply("ok")]) as (base, _received):
        result = _client(base, recorded.append).complete(
            [{"role": "user", "content": "hi"}]
        )
    assert result["text"] == "ok"
    assert len(recorded) == 1
    record = recorded[0]
    assert record.provider == PROVIDER_LOCAL
    assert record.model == MODEL
    assert record.prompt_tokens == PROMPT_TOKENS
    assert record.completion_tokens == COMPLETION_TOKENS
    assert record.total_tokens == TOTAL_TOKENS
    assert record.workspace == current_workspace() == WORKSPACE


def test_a_broken_reply_and_its_retry_are_two_records() -> None:
    recorded: list[UsageRecord] = []
    first = {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}
    second = {"prompt_tokens": 3, "completion_tokens": 4, "total_tokens": 7}
    with fake_server([reply(None, usage=first), reply("fixed", usage=second)]) as (
        base,
        _received,
    ):
        result = _client(base, recorded.append).complete(
            [{"role": "user", "content": "hi"}]
        )
    assert result["text"] == "fixed"
    assert [record.total_tokens for record in recorded] == [2, 7]


def test_a_reply_without_usage_is_still_recorded() -> None:
    recorded: list[UsageRecord] = []
    _status, body = reply("ok")
    body["usage"] = None
    with fake_server([(_status, body)]) as (base, _received):
        _client(base, recorded.append).complete([{"role": "user", "content": "hi"}])
    assert len(recorded) == 1
    assert recorded[0].prompt_tokens is None
    assert recorded[0].completion_tokens is None
    assert recorded[0].total_tokens is None
    assert total_of(recorded[0]) == 0


def test_the_mock_client_writes_nothing(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path))
    client = MockClient([{"text": "hi"}])
    assert client.complete([{"role": "user", "content": "hi"}])["text"] == "hi"
    assert read_all() == []


def test_a_raising_sink_does_not_break_the_call() -> None:
    def sink(_record: UsageRecord) -> None:
        raise RuntimeError("sink down")

    with fake_server([reply("ok")]) as (base, _received):
        result = _client(base, sink).complete([{"role": "user", "content": "hi"}])
    assert result["text"] == "ok"
