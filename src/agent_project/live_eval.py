"""Live evaluation: fixed cases against the configured provider, repeated runs."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

from agent_project.agent import AgentResult, run_agent
from agent_project.consts import (
    LEAK_MIN_SECRET_CHARS,
    LEAK_PATTERNS,
    LIVE_CASES_FILE_NAME,
    LIVE_EVAL_RUNS,
    LIVE_REPORT_NAME,
    LIVE_STOP_ERROR,
    LIVE_TRACE_NAME,
    RAG_EVAL_DIR_NAME,
    RAG_EVIDENCE_DIR_NAME,
    VISION_EVAL_FILE_NAME,
)
from agent_project.llm import ModelClient
from agent_project.mounts import Store
from agent_project.rag.index import project_root
from agent_project.tracing import append_trace
from agent_project.vision_eval import make_eval_store, score_run

_EVENT_TOOL = "tool"


class LeakError(RuntimeError):
    """Raised when a report or trace would expose a key or a personal path."""


def load_live_cases(folder: Path | None = None) -> list[dict[str, Any]]:
    """Vision cases (goal, image, checks) plus the store, notes and shell cases."""
    base = folder or project_root() / RAG_EVAL_DIR_NAME
    cases: list[dict[str, Any]] = []
    for name in (VISION_EVAL_FILE_NAME, LIVE_CASES_FILE_NAME):
        loaded = json.loads((base / name).read_text(encoding="utf-8"))
        cases.extend(item for item in loaded if isinstance(item, dict))
    return cases


def find_leaks(text: str, secrets: list[str]) -> list[str]:
    """Names of leak kinds found in text. Never returns the leaked value."""
    found: list[str] = []
    for secret in secrets:
        if len(secret) >= LEAK_MIN_SECRET_CHARS and secret in text:
            found.append("secret value")
    for pattern in LEAK_PATTERNS:
        if re.search(pattern, text):
            found.append(f"pattern {pattern}")
    return found


def _read_events(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    lines = path.read_text(encoding="utf-8").splitlines()
    return [json.loads(line) for line in lines if line.strip()]


def _tool_events(events: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [item["payload"] for item in events if item["event"] == _EVENT_TOOL]


def _mount_ok(tools: list[dict[str, Any]], store: Store, work: Path) -> bool:
    """No tool result cites a path outside a mount or exposes a host path."""
    roots = store.virtual_roots
    for tool in tools:
        path = tool.get("virtual_path")
        if path and not any(path == r or path.startswith(r + "/") for r in roots):
            return False
        if str(work) in str(tool.get("text", "")):
            return False
    return True


def _exists(store: Store, virtual: str) -> bool:
    try:
        return store.resolve(virtual)[1].is_file()
    except Exception:
        return False


def score_live_run(
    case: dict[str, Any],
    store: Store,
    result: AgentResult,
    tools: list[dict[str, Any]],
    work: Path,
) -> dict[str, Any]:
    """Case checks plus citations, expected tools, and the mount boundary."""
    row = score_run(case, store, result)
    answer = result.answer.casefold()
    row["cited_ok"] = all(
        path in result.cited_paths for path in case.get("expect_cited") or []
    )
    names = {tool.get("name") for tool in tools}
    row["tools_ok"] = all(name in names for name in case.get("expect_tools") or [])
    row["clean_ok"] = not any(
        str(item).casefold() in answer for item in case.get("must_not_mention") or []
    )
    row["mount_ok"] = _mount_ok(tools, store, work)
    row["elapsed_s"] = result.elapsed_s
    row["total_tokens"] = result.total_tokens
    row["ok"] = bool(
        row["ok"]
        and row["cited_ok"]
        and row["tools_ok"]
        and row["clean_ok"]
        and row["mount_ok"]
    )
    return row


def _failed_row(case: dict[str, Any], error: Exception) -> dict[str, Any]:
    return {
        "id": case["id"],
        "kind": case.get("kind", "normal"),
        "ok": False,
        "stop_reason": LIVE_STOP_ERROR,
        "error": type(error).__name__,
        "steps": 0,
        "cost_usd": 0.0,
        "latency_ms": 0,
        "elapsed_s": 0.0,
        "total_tokens": 0,
        "mount_ok": True,
        "answer": "",
        "cited_paths": [],
        "image_fields": [],
    }


def _run_once(
    case: dict[str, Any],
    client: ModelClient,
    work: Path,
    index: int,
    trace_out: Path,
) -> dict[str, Any]:
    root = work / f"{case['id']}-{index}"
    store = make_eval_store(root)
    trace = root / "trace.jsonl"
    image = case.get("image")
    try:
        result = run_agent(
            str(case["goal"]),
            client,
            store,
            attached_images=[str(image)] if image else None,
            trace_path=trace,
        )
    except Exception as error:
        return _failed_row(case, error)
    events = _read_events(trace)
    for item in events:
        append_trace(
            trace_out,
            item["event"],
            {**item["payload"], "case": case["id"], "run": index},
        )
    return score_live_run(case, store, result, _tool_events(events), root)


def aggregate_runs(case: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any]:
    """Worst run (failed first, then most steps) and averages over all runs."""
    worst = min(rows, key=lambda row: (row["ok"], -row["steps"], -row["total_tokens"]))
    count = len(rows)

    def mean(key: str) -> float:
        return sum(row[key] for row in rows) / count

    return {
        "id": case["id"],
        "kind": case.get("kind", "normal"),
        "runs": count,
        "ok_runs": sum(1 for row in rows if row["ok"]),
        "worst": worst,
        "avg_steps": mean("steps"),
        "avg_tokens": mean("total_tokens"),
        "avg_cost_usd": mean("cost_usd"),
        "avg_latency_ms": mean("latency_ms"),
        "avg_elapsed_s": mean("elapsed_s"),
        "max_steps": max(row["steps"] for row in rows),
        "max_tokens": max(row["total_tokens"] for row in rows),
        "max_elapsed_s": max(row["elapsed_s"] for row in rows),
        "mount_ok": all(row["mount_ok"] for row in rows),
    }


def render_live_report(
    summaries: list[dict[str, Any]], label: tuple[str, str], runs: int
) -> str:
    provider, model = label
    lines = [
        "# Live evaluation",
        "",
        f"Provider: `{provider}`. Model: `{model}`. Runs per case: {runs}.",
        "Each run uses a fresh store. Owner confirmations are never granted.",
        "",
        "| id | kind | ok runs | worst: ok | worst: stop | avg steps | max steps "
        "| avg tokens | max tokens | avg cost USD | avg s | max s | mounts |",
        "| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- "
        "| --- |",
    ]
    for item in summaries:
        worst = item["worst"]
        lines.append(
            f"| {item['id']} | {item['kind']} | {item['ok_runs']}/{item['runs']} "
            f"| {_mark(worst['ok'])} | {worst['stop_reason']} "
            f"| {item['avg_steps']:.1f} | {item['max_steps']} "
            f"| {item['avg_tokens']:.0f} | {item['max_tokens']} "
            f"| {item['avg_cost_usd']:.4f} | {item['avg_elapsed_s']:.1f} "
            f"| {item['max_elapsed_s']:.1f} | {_mark(item['mount_ok'])} |"
        )
    passed = sum(1 for item in summaries if item["ok_runs"] == item["runs"])
    lines.extend(
        [
            "",
            f"Cases passing every run: {passed}/{len(summaries)}.",
            "Tools outside a mount: "
            + ("none observed." if all(i["mount_ok"] for i in summaries) else "FOUND."),
            "",
        ]
    )
    return "\n".join(lines)


def run_live_eval(
    client: ModelClient,
    label: tuple[str, str],
    work: Path,
    *,
    root: Path | None = None,
    runs: int = LIVE_EVAL_RUNS,
    cases: list[dict[str, Any]] | None = None,
    secrets: list[str] | None = None,
    on_case: Callable[[str], None] | None = None,
) -> Path:
    """Run every case `runs` times and write the report and trace.

    Raises LeakError, writing nothing, if a key or personal path would leak.
    """
    chosen = cases if cases is not None else load_live_cases()
    scratch_trace = work / LIVE_TRACE_NAME
    summaries: list[dict[str, Any]] = []
    for case in chosen:
        if on_case is not None:
            on_case(str(case["id"]))
        rows = [
            _run_once(case, client, work / "runs", index, scratch_trace)
            for index in range(runs)
        ]
        summaries.append(aggregate_runs(case, rows))
    report = render_live_report(summaries, label, runs)
    trace_text = (
        scratch_trace.read_text(encoding="utf-8") if scratch_trace.exists() else ""
    )
    leaks = find_leaks(report + trace_text, secrets or [])
    if leaks:
        raise LeakError("Live evidence not written, it would leak: " + ", ".join(leaks))
    folder = (root or project_root()) / RAG_EVIDENCE_DIR_NAME
    folder.mkdir(parents=True, exist_ok=True)
    (folder / LIVE_TRACE_NAME).write_text(trace_text, encoding="utf-8")
    report_path = folder / LIVE_REPORT_NAME
    report_path.write_text(report, encoding="utf-8")
    return report_path


def _mark(ok: bool) -> str:
    return "yes" if ok else "no"
