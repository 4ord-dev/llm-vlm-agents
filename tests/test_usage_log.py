"""The usage file is one JSON line per call and survives a bad line."""

from __future__ import annotations

import json
import threading

from agent_project.consts import AGENTIC_HOME_ENV
from agent_project.usage_log import (
    UsageRecord,
    append,
    read_all,
    total_of,
    usage_path,
)

THREAD_COUNT = 8
APPENDS_PER_THREAD = 50
SAMPLE_TS = "2026-12-09T14:03:00+01:00"


def _record(model: str = "m", ts: str = SAMPLE_TS) -> UsageRecord:
    return UsageRecord(
        ts=ts,
        provider="local",
        model=model,
        prompt_tokens=3,
        completion_tokens=4,
        total_tokens=7,
        workspace="/work",
    )


def test_append_writes_one_json_line_per_record(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path))
    append(_record("first", "2026-12-09T14:03:00+01:00"))
    append(_record("second", "2026-12-09T14:04:00+01:00"))
    lines = usage_path().read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    parsed = [json.loads(line) for line in lines]
    assert [row["model"] for row in parsed] == ["first", "second"]
    assert read_all()[0].model == "first"


def test_threads_keep_every_line_intact(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path))

    def worker(index: int) -> None:
        for step in range(APPENDS_PER_THREAD):
            stamp = f"2026-12-09T14:{index:02d}:{step:02d}+01:00"
            append(_record(f"{index}-{step}", stamp))

    threads = [
        threading.Thread(target=worker, args=(index,)) for index in range(THREAD_COUNT)
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    lines = usage_path().read_text(encoding="utf-8").splitlines()
    assert len(lines) == THREAD_COUNT * APPENDS_PER_THREAD
    models = {json.loads(line)["model"] for line in lines}
    assert len(models) == THREAD_COUNT * APPENDS_PER_THREAD


def test_corrupt_and_blank_lines_are_skipped(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path))
    path = usage_path()
    good = json.dumps(
        {
            "ts": SAMPLE_TS,
            "provider": "local",
            "model": "kept",
            "workspace": "",
        },
        separators=(",", ":"),
    )
    path.write_text(f"{good}\nnot json\n\n[]\n{good}\n", encoding="utf-8")
    records = read_all()
    assert len(records) == 2
    assert records[0].prompt_tokens is None
    assert records[0].model == "kept"


def test_a_missing_file_is_empty(tmp_path) -> None:
    assert read_all(tmp_path / "missing.jsonl") == []


def test_none_tokens_round_trip(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path))
    record = UsageRecord(
        ts=SAMPLE_TS,
        provider="local",
        model="m",
        prompt_tokens=None,
        completion_tokens=None,
        total_tokens=None,
        workspace="",
    )
    append(record)
    assert read_all() == [record]


def test_total_of_prefers_total_then_parts() -> None:
    base = _record()
    assert total_of(base) == 7
    assert total_of(UsageRecord(SAMPLE_TS, "local", "m", 3, 4, None, "")) == 7
    assert total_of(UsageRecord(SAMPLE_TS, "local", "m", 3, None, None, "")) == 3
    assert total_of(UsageRecord(SAMPLE_TS, "local", "m", None, 4, None, "")) == 4
    assert total_of(UsageRecord(SAMPLE_TS, "local", "m", None, None, None, "")) == 0
    assert total_of(UsageRecord(SAMPLE_TS, "local", "m", 3, 4, 0, "")) == 0


def test_an_unwritable_home_does_not_raise(tmp_path, monkeypatch) -> None:
    blocked = tmp_path / "not-a-directory"
    blocked.write_text("x", encoding="utf-8")
    monkeypatch.setenv(AGENTIC_HOME_ENV, str(blocked))
    append(_record())
