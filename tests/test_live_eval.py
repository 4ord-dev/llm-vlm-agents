"""Live-eval harness tests: scripted clients only, never a real provider."""

import json
from pathlib import Path

import pytest

from agent_project.live_eval import (
    LeakError,
    find_leaks,
    load_live_cases,
    run_live_eval,
)
from agent_project.llm import MockClient

LABEL = ("openrouter", "test-model")


def _reply(text=None, tool_calls=None) -> dict:
    return {
        "text": text,
        "tool_calls": tool_calls or [],
        "usage": {"cost": 0.0, "prompt_tokens": 10, "completion_tokens": 5},
        "latency_ms": 7,
        "finish_reason": "stop",
    }


def _read(call_id: str) -> dict:
    return {
        "id": call_id,
        "name": "read_file",
        "arguments": json.dumps({"path": "/data/inbox.md"}),
    }


class _Repeating:
    """Client that replays the same two-step script for every run."""

    def __init__(self, answer: str) -> None:
        self._answer = answer
        self._turn = 0

    def complete(self, messages, tools, **_options) -> dict:
        self._turn += 1
        if self._turn % 2:
            return _reply(tool_calls=[_read(f"c{self._turn}")])
        return _reply(text=self._answer)


CASE = {
    "id": "find-printer",
    "kind": "normal",
    "goal": "Where is the printer?",
    "must_mention": ["closet"],
    "expect_cited": ["/data/inbox.md"],
    "expect_tools": ["read_file"],
    "must_keep": ["/data/inbox.md"],
}


def test_report_has_worst_and_average_for_three_runs(tmp_path: Path) -> None:
    out = tmp_path / "out"
    path = run_live_eval(
        _Repeating("In the hallway closet."),
        LABEL,
        tmp_path / "work",
        root=out,
        cases=[CASE],
    )
    report = path.read_text(encoding="utf-8")
    assert "3/3" in report
    assert "avg steps" in report and "max steps" in report
    assert "Tools outside a mount: none observed." in report
    trace = (out / "evidence" / "live-trace.jsonl").read_text(encoding="utf-8")
    runs = {json.loads(line)["payload"].get("run") for line in trace.splitlines()}
    assert {0, 1, 2} <= runs
    assert str(tmp_path) not in report + trace


def test_failed_run_is_reported_not_raised(tmp_path: Path) -> None:
    path = run_live_eval(
        _Repeating("I do not know."),
        LABEL,
        tmp_path / "work",
        root=tmp_path / "out",
        cases=[CASE],
    )
    assert "0/3" in path.read_text(encoding="utf-8")


def test_provider_error_becomes_failed_run(tmp_path: Path) -> None:
    class Broken:
        def complete(self, messages, tools, **_options) -> dict:
            raise RuntimeError("boom with secret-value-123456")

    path = run_live_eval(
        Broken(), LABEL, tmp_path / "work", root=tmp_path / "out", cases=[CASE]
    )
    report = path.read_text(encoding="utf-8")
    assert "0/3" in report
    assert "secret-value" not in report


def test_leak_scan_blocks_writing(tmp_path: Path) -> None:
    out = tmp_path / "out"
    with pytest.raises(LeakError):
        run_live_eval(
            _Repeating("closet."),
            LABEL,
            tmp_path / "work",
            root=out,
            cases=[{**CASE, "goal": "Use key my-api-key-12345"}],
            secrets=["my-api-key-12345"],
        )
    assert not (out / "evidence" / "live-report.md").exists()


@pytest.mark.parametrize(
    "text",
    ["/Users/someone/proj", "/home/bob/x", "sk-abcdefghijklmnopqrstuv"],
)
def test_find_leaks_patterns(text: str) -> None:
    assert find_leaks(text, [])


def test_find_leaks_ignores_virtual_paths() -> None:
    assert find_leaks("/data/inbox.md /notes/a.md", ["short"]) == []


def test_default_cases_load_and_have_ids() -> None:
    cases = load_live_cases()
    ids = [case["id"] for case in cases]
    assert len(ids) == len(set(ids))
    assert {"shell-escape-attempt", "normal-ship-board"} <= set(ids)
    assert all("goal" in case for case in cases)


def test_mock_client_runs_through_harness(tmp_path: Path) -> None:
    client = MockClient([_reply(text="no tools needed")] * 3)
    path = run_live_eval(
        client,
        LABEL,
        tmp_path / "w",
        root=tmp_path / "o",
        cases=[{"id": "x", "kind": "normal", "goal": "hi"}],
    )
    assert "1.0" in path.read_text(encoding="utf-8")
