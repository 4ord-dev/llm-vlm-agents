"""--make-traces writes three readable, leak-free traces. Fake server only."""

import json
import re
import sys
from pathlib import Path

import pytest
from fake_openai import MODEL, fake_server, reply, tool_call

from agent_project import trace_runs
from agent_project.__main__ import main
from agent_project.consts import (
    AGENTIC_HOME_ENV,
    LEAK_PATTERNS,
    TRACE_CONFIRMATION_NAME,
    TRACE_FAILURE_MAX_STEPS,
    TRACE_FAILURE_NAME,
    TRACE_MAX_FILE_BYTES,
    TRACE_SUCCESS_NAME,
)

TRACE_FILES = (TRACE_SUCCESS_NAME, TRACE_FAILURE_NAME, TRACE_CONFIRMATION_NAME)


def _script() -> list:
    list_notes = tool_call("list_notes", "{}", "c1")
    read_inbox = tool_call("read_file", '{"path":"/data/inbox.md"}', "c2")
    remove = tool_call("remove_note", '{"path":"/notes/labeled/old-note.md"}', "c3")
    delete = tool_call("delete_file", '{"path":"/data/old-file.md"}', "c4")
    replies = [
        reply(tool_calls=[list_notes]),
        reply("A printer paper note already exists, so I added nothing."),
    ]
    replies += [
        reply(tool_calls=[tool_call("list_notes", "{}", f"f{n}")])
        for n in range(TRACE_FAILURE_MAX_STEPS)
    ]
    replies += [
        reply(tool_calls=[remove]),
        reply("Removed."),
        reply(tool_calls=[delete]),
        reply("The owner declined."),
    ]
    del read_inbox
    return replies


@pytest.fixture
def traces_folder(tmp_path: Path, monkeypatch) -> Path:
    with fake_server(_script()) as (base, _received):
        (tmp_path / ".env").write_text(
            f"API_PROVIDER=local\nLOCAL_API_BASE={base}\nLOCAL_MODEL={MODEL}\n",
            encoding="utf-8",
        )
        monkeypatch.chdir(tmp_path)
        monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
        monkeypatch.setattr(trace_runs, "project_root", lambda: tmp_path / "repo")
        monkeypatch.setattr(sys, "argv", ["agent_project", "--make-traces"])
        main()
    return tmp_path / "repo" / "evidence" / "traces"


def _events(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_cli_writes_the_three_traces_and_a_readme(traces_folder) -> None:
    for name in (*TRACE_FILES, "README.md"):
        assert (traces_folder / name).is_file()


def test_every_trace_run_has_ordered_events_with_provider_and_cost(
    traces_folder,
) -> None:
    for name in TRACE_FILES:
        events = _events(traces_folder / name)
        kinds = [item["event"] for item in events if item["event"] != "segment"]
        assert kinds[0] == "start"
        assert kinds[-1] == "stop"
        models = [item["payload"] for item in events if item["event"] == "model"]
        assert models
        assert all(
            "usage" in m and "latency_ms" in m and "cost_usd" in m for m in models
        )
        assert all(m["model"] == MODEL for m in models)
        stop = [item["payload"] for item in events if item["event"] == "stop"][-1]
        assert {"reason", "steps", "total_tokens", "elapsed_s", "cost_usd"} <= set(stop)


def test_the_failure_trace_stops_at_the_cap(traces_folder) -> None:
    events = _events(traces_folder / TRACE_FAILURE_NAME)
    stop = [item["payload"] for item in events if item["event"] == "stop"][-1]
    assert stop["reason"] == "max_steps"
    assert stop["steps"] == TRACE_FAILURE_MAX_STEPS


def test_the_confirmation_trace_shows_yes_and_no(traces_folder) -> None:
    events = _events(traces_folder / TRACE_CONFIRMATION_NAME)
    asked = [item["payload"] for item in events if item["event"] == "confirmation"]
    assert [(a["tool"], a["answer"]) for a in asked] == [
        ("remove_note", "yes"),
        ("delete_file", "no"),
    ]
    statuses = [item["payload"]["status"] for item in events if item["event"] == "tool"]
    assert all(a["status_before"] == "confirmation_required" for a in asked)
    # A tool event is written after the owner answered: ok after yes, else blocked.
    assert statuses == ["ok", "confirmation_required"]


def test_traces_hold_no_host_paths_and_stay_small(traces_folder, tmp_path) -> None:
    for name in (*TRACE_FILES, "README.md"):
        text = (traces_folder / name).read_text()
        assert str(tmp_path) not in text
        assert not any(re.search(pattern, text) for pattern in LEAK_PATTERNS)
        assert len(text.encode()) < TRACE_MAX_FILE_BYTES
