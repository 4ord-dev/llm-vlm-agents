"""Widget retries: normaliser forgiveness, repeats, fallback render, history stubs."""

from __future__ import annotations

import copy
import json

from agent_project.agent import run_agent
from agent_project.consts import STATUS_INVALID, WIDGET_MAX_INVALID
from agent_project.llm import MockClient
from agent_project.widget_check import normalisation_notes, validate_spec
from agent_project.widget_help import load_example
from agent_project.widget_retry import stub_failed_widget_calls

_NUMERIC = ("rows", "cols", "interval_ms", "index", "lo", "hi")


def _mangle(node):
    """Rewrite a valid spec the way the poisoned chat did."""
    if isinstance(node, list):
        for item in node:
            _mangle(item)
    elif isinstance(node, dict):
        for field in _NUMERIC:
            if isinstance(node.get(field), int):
                node[field] = str(node[field])
        if node.get("op") == "if":
            node["op"] = "set"
            node["key"] = "x"
            node["expr"] = "1"
        for value in node.values():
            _mangle(value)


def _call(call_id: str, arguments: dict) -> dict:
    return {"id": call_id, "name": "show_widget", "arguments": json.dumps(arguments)}


def _reply(calls=None, text=None) -> dict:
    return {
        "text": text,
        "tool_calls": calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": "stop",
    }


def _tools(trace) -> list[dict]:
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    return [e["payload"] for e in events if e["event"] == "tool"]


def test_poisoned_snake_spec_normalises_into_a_valid_one() -> None:
    spec = copy.deepcopy(load_example("snake"))
    _mangle(spec)
    assert validate_spec(spec)[1] == []


def test_set_with_cond_becomes_if_with_a_note() -> None:
    spec = {
        "state": {"n": 0},
        "root": {
            "type": "button",
            "label": "go",
            "on_click": [
                {
                    "op": "set",
                    "key": "n",
                    "cond": "n > 1",
                    "then": [{"op": "message", "text": "big"}],
                    "else": [],
                }
            ],
        },
    }
    assert validate_spec(spec)[1] == []
    assert normalisation_notes(spec) == ["normalised: set+cond \u2192 if"]


def test_cond_on_a_plain_action_gets_the_steering_hint() -> None:
    spec = {
        "state": {},
        "root": {
            "type": "button",
            "label": "go",
            "on_click": [{"op": "set", "key": "n", "expr": "1", "cond": "true"}],
        },
    }
    errors = validate_spec(spec)[1]
    assert any("{op:'if', cond, then, else}" in error for error in errors)


def test_identical_resend_is_refused_and_not_counted(tmp_path, store) -> None:
    trace = tmp_path / "trace.jsonl"
    bad = {"title": "S", "spec": {"state": {}, "root": {"type": "nope"}}}
    replies = [_reply([_call(f"c{i}", bad)]) for i in range(WIDGET_MAX_INVALID)]
    run_agent(
        "widget", MockClient([*replies, _reply(text="done")]), store, trace_path=trace
    )
    texts = [item["text"] for item in _tools(trace)]
    assert "unknown" in texts[0] or "type" in texts[0]
    assert all(
        "identical to your last invalid spec" in text.lower() for text in texts[1:]
    )
    assert not any("Stop retrying" in text for text in texts)


def test_after_three_invalid_tries_the_catalog_example_is_rendered(
    tmp_path, store
) -> None:
    trace = tmp_path / "trace.jsonl"
    replies = [
        _reply(
            [
                _call(
                    f"c{i}",
                    {
                        "title": "Snake",
                        "spec": {"state": {}, "root": {"type": f"snake{i}"}},
                    },
                )
            ]
        )
        for i in range(WIDGET_MAX_INVALID + 1)
    ]
    run_agent(
        "snake", MockClient([*replies, _reply(text="done")]), store, trace_path=trace
    )
    last = _tools(trace)[-1]
    assert last["status"] == "ok"
    assert "Rendered example 'snake' instead" in last["text"]


def test_failed_widget_arguments_are_stubbed_in_history() -> None:
    big = json.dumps({"spec": {"state": {}, "root": {"type": "x" * 500}}})
    messages = [
        {
            "role": "assistant",
            "tool_calls": [
                {"id": "a", "function": {"name": "show_widget", "arguments": big}},
                {"id": "b", "function": {"name": "show_widget", "arguments": big}},
            ],
        },
        {
            "role": "tool",
            "tool_call_id": "a",
            "content": json.dumps({"status": STATUS_INVALID}),
        },
        {"role": "tool", "tool_call_id": "b", "content": json.dumps({"status": "ok"})},
    ]
    stub_failed_widget_calls(messages)
    calls = messages[0]["tool_calls"]
    assert "omitted" in calls[0]["function"]["arguments"]
    assert calls[1]["function"]["arguments"] == big
