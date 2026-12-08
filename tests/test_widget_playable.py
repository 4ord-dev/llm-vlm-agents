"""Playable widgets: smoke play, controls honesty, retry cap, truncated calls."""

from __future__ import annotations

import json
from pathlib import Path

from agent_project.agent import run_agent
from agent_project.consts import WIDGET_MAX_INVALID
from agent_project.llm import MockClient
from agent_project.tools import execute_tool
from agent_project.widget_check import validate_spec
from agent_project.widget_help import help_text, load_example
from agent_project.widget_normalise import normalise_spec

FIXTURES = Path(__file__).parent / "fixtures" / "widgets"


def _fixture(name: str) -> dict:
    return json.loads((FIXTURES / f"{name}.json").read_text(encoding="utf-8"))


def _call(call_id: str, name: str, arguments: dict) -> dict:
    return {"id": call_id, "name": name, "arguments": json.dumps(arguments)}


def _reply(text=None, calls=None, finish="stop") -> dict:
    return {
        "text": text,
        "tool_calls": calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": finish,
    }


def test_catalog_snake_stays_valid() -> None:
    assert validate_spec(load_example("snake"))[1] == []


def test_game_that_ends_on_tick_two_is_invalid() -> None:
    errors = validate_spec(_fixture("snake_tick_bug"))[1]
    assert errors and "game ends on tick 2 right after Start" in errors[0]
    assert "state after" in errors[0]


def test_moving_widget_without_keys_is_invalid_with_a_hint() -> None:
    errors = validate_spec(_fixture("snake_no_keys"))[1]
    assert any("add a keys block" in error for error in errors)


def test_show_widget_reports_controls() -> None:
    result = execute_tool(None, "show_widget", {"example": "snake", "title": "S"})
    controls = json.loads(result.text)["controls"]
    assert controls == ["ArrowUp", "ArrowDown", "ArrowLeft", "ArrowRight"]
    counter = json.loads(
        execute_tool(None, "show_widget", {"example": "counter", "title": "C"}).text
    )
    assert counter["controls"] == [] and "cannot steer" in counter["note"]


def test_help_for_a_catalog_topic_points_at_the_example() -> None:
    short = help_text("snake")
    assert short.startswith('Ready: call show_widget(example="snake"')
    assert len(short) < len(help_text("snake", full=True)) / 2


def test_normaliser_lifts_tick_fields_and_wraps_actions() -> None:
    spec = {
        "state": {"n": 0},
        "root": {"type": "text", "text": "x"},
        "interval_ms": 200,
        "running": "true",
        "actions": {"op": "add", "key": "n", "expr": "1"},
    }
    tick = normalise_spec(spec)["tick"]
    assert tick["interval_ms"] == 200
    assert tick["actions"] == [{"op": "add", "key": "n", "expr": "1"}]
    bare = normalise_spec({**spec, "tick": [{"op": "stop_tick"}]})
    assert bare["tick"]["actions"] == [{"op": "stop_tick"}]


def test_truncated_tool_call_is_not_executed(tmp_path, store) -> None:
    trace = tmp_path / "trace.jsonl"
    replies = [
        _reply(
            calls=[_call("a", "show_widget", {"example": "counter", "title": "C"})],
            finish="length",
        ),
        _reply(text="done"),
    ]
    run_agent("widget", MockClient(replies), store, trace_path=trace)
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    tool = next(e["payload"] for e in events if e["event"] == "tool")
    assert tool["status"] == "not_executed" and "cut off" in tool["text"]


def test_fourth_invalid_widget_is_refused_without_echoing_the_spec(
    tmp_path, store
) -> None:
    trace = tmp_path / "trace.jsonl"
    secret = "ZZZ-LEAK"
    calls = [
        _reply(
            calls=[
                _call(
                    f"c{i}",
                    "show_widget",
                    {
                        "title": f"T{i}",
                        "spec": {"state": {}, "root": {"type": f"{secret}{i}"}},
                    },
                )
            ]
        )
        for i in range(WIDGET_MAX_INVALID + 1)
    ]
    run_agent(
        "widget", MockClient([*calls, _reply(text="done")]), store, trace_path=trace
    )
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    tools = [e["payload"] for e in events if e["event"] == "tool"]
    assert len(tools) == WIDGET_MAX_INVALID + 1
    assert "Stop retrying" in tools[WIDGET_MAX_INVALID - 1]["text"]
    assert "Stop retrying" in tools[-1]["text"]
    assert secret not in tools[-1]["text"]
