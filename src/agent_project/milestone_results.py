"""Turn evaluation result files and agent traces into table rows."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from statistics import fmean
from typing import Any

from agent_project.consts import (
    LIVE_STOP_ERROR,
    MILESTONE_RESULT_KIND_LIVE,
    MILESTONE_RESULT_KIND_RAG,
    MILESTONE_RESULT_KIND_VISION,
)


@dataclass(frozen=True)
class ResultRow:
    """One line of the results table."""

    case: str
    expected: str
    got: str
    passed: bool
    tokens: int
    cost_usd: float
    latency_ms: int | None
    baseline: bool = False


@dataclass(frozen=True)
class TraceRow:
    """One event of an agent trace."""

    event: str
    tool: str
    status: str
    tokens: int
    cost_usd: float
    latency_ms: int | None


def _known_latency(raw: Any) -> int | None:
    """A missing measurement stays missing; a number is whole milliseconds."""
    if raw is None:
        return None
    return round(raw)


def _mean_latency(runs: list[Any]) -> int | None:
    """Mean latency of the runs that finished. None when every run errored."""
    timed = [
        run
        for run in runs
        if isinstance(run, dict) and run.get("stop_reason") != LIVE_STOP_ERROR
    ]
    if not timed:
        return None
    return round(fmean(float(run.get("latency_ms") or 0) for run in timed))


def _load(path: Path) -> dict[str, Any]:
    try:
        loaded = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return loaded if isinstance(loaded, dict) else {}


def _vision_rows(data: dict[str, Any]) -> list[ResultRow]:
    rows = []
    for row in data.get("rows", []):
        runs = row.get("runs", 1)
        ok_runs = row.get("ok_runs", 0)
        tokens = row.get("avg_prompt_tokens", 0) + row.get("avg_completion_tokens", 0)
        rows.append(
            ResultRow(
                case=str(row.get("id", "")),
                expected=str(row.get("kind", "")),
                got=f"{row.get('stop_reason', '')} \u00b7 {ok_runs}/{runs}",
                passed=bool(row.get("ok")),
                tokens=round(tokens),
                cost_usd=float(row.get("avg_cost_usd", 0.0)),
                latency_ms=_known_latency(row.get("avg_latency_ms")),
            )
        )
    return rows


def _live_rows(data: dict[str, Any]) -> list[ResultRow]:
    rows = []
    for case in data.get("cases", []):
        runs = case.get("rows", [])
        if not runs:
            continue
        good = sum(1 for run in runs if run.get("ok"))
        rows.append(
            ResultRow(
                case=str(case.get("id", "")),
                expected=str(case.get("kind", "")),
                got=f"{good}/{len(runs)} runs",
                passed=good == len(runs),
                tokens=round(fmean(run.get("total_tokens", 0) for run in runs)),
                cost_usd=fmean(run.get("cost_usd", 0.0) for run in runs),
                latency_ms=_mean_latency(runs),
            )
        )
    return rows


def _rag_rows(data: dict[str, Any]) -> list[ResultRow]:
    if not data:
        return []
    questions = data.get("questions", 0)
    runs = data.get("model_runs", 0)
    tokens = data.get("prompt_tokens", 0) + data.get("completion_tokens", 0)
    answerable = data.get("answerable", 0)
    hits = data.get("retrieval_hits", 0)
    rules = data.get("rules_answers", 0)
    worst = data.get("model_worst", 0)
    second_ok = data.get("second_search_ok", 0)
    second_runs = data.get("second_search_runs", 0)
    return [
        ResultRow(
            "retrieval",
            f"{answerable} found",
            f"{hits}",
            hits == answerable,
            0,
            0.0,
            None,
            baseline=True,
        ),
        ResultRow(
            "answers, rules",
            f"{questions}",
            f"{rules}",
            rules == questions,
            0,
            0.0,
            None,
            baseline=True,
        ),
        ResultRow(
            "answers, model (worst run)",
            f"{questions}",
            f"{worst}",
            worst == questions,
            tokens,
            float(data.get("cost_usd", 0.0)),
            _known_latency(data.get("avg_latency_ms")),
        ),
        ResultRow(
            "second search",
            f"{second_runs} of {runs} runs",
            f"{second_ok}",
            second_ok == second_runs,
            0,
            0.0,
            None,
        ),
    ]


_PARSERS = {
    MILESTONE_RESULT_KIND_VISION: _vision_rows,
    MILESTONE_RESULT_KIND_LIVE: _live_rows,
    MILESTONE_RESULT_KIND_RAG: _rag_rows,
}


def load_result_rows(kind: str, path: Path) -> list[ResultRow]:
    """Rows for one results file; an unreadable or unknown file gives no rows."""
    parser = _PARSERS.get(kind)
    if parser is None or not path.is_file():
        return []
    return parser(_load(path))


def load_trace_rows(path: Path) -> list[TraceRow]:
    """Events of a `.jsonl` trace, one row each, skipping broken lines."""
    rows: list[TraceRow] = []
    try:
        lines = path.read_text(encoding="utf-8").splitlines()
    except OSError:
        return rows
    for line in lines:
        try:
            item = json.loads(line)
        except ValueError:
            continue
        payload = item.get("payload", {}) if isinstance(item, dict) else {}
        usage = payload.get("usage") or {}
        rows.append(
            TraceRow(
                event=str(item.get("event", "")),
                tool=str(payload.get("name") or payload.get("tool") or ""),
                status=str(payload.get("status") or payload.get("reason") or ""),
                tokens=int(
                    usage.get("total_tokens") or payload.get("total_tokens") or 0
                ),
                cost_usd=float(payload.get("cost_usd") or 0.0),
                latency_ms=_known_latency(payload.get("latency_ms")),
            )
        )
    return rows
