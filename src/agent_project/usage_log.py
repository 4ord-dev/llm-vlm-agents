"""Append-only log of model calls, one JSON line per call."""

from __future__ import annotations

import json
import logging
import threading
from dataclasses import asdict, dataclass
from pathlib import Path

from agent_project.consts import USAGE_FILE_NAME
from agent_project.paths import agentic_home

_LOCK = threading.Lock()
_WORKSPACE = ""
_WARNED = False
_LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class UsageRecord:
    """One model call. Token fields stay None when the server sent no usage."""

    ts: str
    provider: str
    model: str
    prompt_tokens: int | None
    completion_tokens: int | None
    total_tokens: int | None
    workspace: str
    upstream: str = ""
    cost: float | None = None


def usage_path() -> Path:
    """The global usage file under the Agentic home directory."""
    return agentic_home() / USAGE_FILE_NAME


def set_workspace(path: str) -> None:
    """Remember the workspace folder for records written after this call."""
    global _WORKSPACE
    _WORKSPACE = path


def current_workspace() -> str:
    """The workspace path set by the chat controller, or "" for the global scope."""
    return _WORKSPACE


def append(record: UsageRecord) -> None:
    """Add one line. An unwritable path is logged once and never raised."""
    line = json.dumps(asdict(record), ensure_ascii=False, separators=(",", ":")) + "\n"
    try:
        _write_line(line)
    except OSError as error:
        _warn_once(error)


def read_all(path: Path | None = None) -> list[UsageRecord]:
    """Every intact record, oldest first. A missing file is an empty log."""
    target = usage_path() if path is None else path
    if not target.is_file():
        return []
    records: list[UsageRecord] = []
    with target.open(encoding="utf-8") as handle:
        for line in handle:
            record = _parse(line)
            if record is not None:
                records.append(record)
    records.sort(key=lambda record: record.ts)
    return records


def total_of(record: UsageRecord) -> int:
    """total_tokens, else the parts that exist, else 0."""
    if record.total_tokens is not None:
        return record.total_tokens
    present = [
        part
        for part in (record.prompt_tokens, record.completion_tokens)
        if part is not None
    ]
    if not present:
        return 0
    return sum(present)


def _write_line(line: str) -> None:
    with _LOCK:
        path = usage_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("a", encoding="utf-8") as handle:
            handle.write(line)


def _warn_once(error: OSError) -> None:
    global _WARNED
    with _LOCK:
        if _WARNED:
            return
        _WARNED = True
    _LOG.warning("usage log was not written: %s", error)


def _parse(line: str) -> UsageRecord | None:
    text = line.strip()
    if not text:
        return None
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        return None
    if not isinstance(data, dict):
        return None
    return UsageRecord(
        ts=str(data.get("ts") or ""),
        provider=str(data.get("provider") or ""),
        model=str(data.get("model") or ""),
        prompt_tokens=_int_or_none(data.get("prompt_tokens")),
        completion_tokens=_int_or_none(data.get("completion_tokens")),
        total_tokens=_int_or_none(data.get("total_tokens")),
        workspace=str(data.get("workspace") or ""),
        upstream=str(data.get("upstream") or ""),
        cost=_float_or_none(data.get("cost")),
    )


def _int_or_none(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value


def _float_or_none(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return float(value)
