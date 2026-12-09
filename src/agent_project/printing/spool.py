"""Prepared print jobs: files in the spool folder and what the card may change."""

from __future__ import annotations

import secrets
import threading
from dataclasses import dataclass, field
from pathlib import Path

from agent_project.consts import PRINT_SUBJECT_PREFIX
from agent_project.paths import global_home
from agent_project.printing.constants import (
    PRINT_ID_BYTES,
    PRINT_ID_PREFIX,
    SPOOL_DIR_NAME,
)


@dataclass
class PrintJob:
    """A rendered document that has not been sent. The owner may change options."""

    print_id: str
    title: str
    pdf_path: Path
    preview_path: Path | None
    pages: int
    paper: str
    printer: str
    printer_name: str = ""
    prepared_printer: str = ""
    prepared_name: str = ""
    copies: int = 1
    source: str = ""
    sent: bool = False
    result: str = ""
    job_id: str = ""
    queued: bool = False


@dataclass
class PrintSpool:
    """All jobs of this process, newest last."""

    root: Path
    jobs: dict[str, PrintJob] = field(default_factory=dict)
    _lock: threading.Lock = field(default_factory=threading.Lock)

    def new_id(self) -> str:
        return f"{PRINT_ID_PREFIX}{secrets.token_hex(PRINT_ID_BYTES)}"

    def add(self, job: PrintJob) -> None:
        with self._lock:
            self.jobs[job.print_id] = job

    def by_job_id(self, job_id: str) -> PrintJob | None:
        """The job this app sent as CUPS job `job_id`, or None for foreign ones."""
        with self._lock:
            return next(
                (item for item in self.jobs.values() if item.job_id == job_id), None
            )

    def get(self, print_id: str) -> PrintJob | None:
        with self._lock:
            return self.jobs.get(print_id)


def describe_job(subject: str) -> str:
    """A text preview of a pending print for the terminal, or an empty string."""
    job = print_spool().get(subject.removeprefix(PRINT_SUBJECT_PREFIX))
    if job is None:
        return ""
    return (
        f"{job.title}: {job.pages} page(s) on {job.paper}, "
        f"{job.copies} cop{'y' if job.copies == 1 else 'ies'} to {job.printer}"
    )


_SPOOL: list[PrintSpool] = []


def print_spool() -> PrintSpool:
    """The process-wide spool, created on first use under the app home."""
    if not _SPOOL:
        root = global_home() / SPOOL_DIR_NAME
        root.mkdir(parents=True, exist_ok=True)
        _SPOOL.append(PrintSpool(root))
    return _SPOOL[0]


def reset_spool() -> None:
    """Forget the spool (tests point the app home somewhere new)."""
    _SPOOL.clear()
