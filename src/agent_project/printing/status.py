"""Why a printer or a job cannot print, from IPP (never from localized words)."""

from __future__ import annotations

import re
import shutil
import subprocess
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

from agent_project.printing.constants import (
    IPP_BASE,
    IPPTOOL,
    LPSTAT,
    MESSAGE_MAX_CHARS,
    STATE_IDLE,
    STATE_PRINTING,
    STATE_STOPPED,
    STATE_UNKNOWN,
    STATE_UNREACHABLE,
    STATUS_TIMEOUT_S,
)
from agent_project.printing.reasons import (
    SEVERITY_ERROR,
    SEVERITY_INFO,
    Problem,
    problem_for,
    split_keyword,
)

_ATTRIBUTE = re.compile(r"^\s*([a-z0-9-]+) \([^)]*\) = (.*)$")
_REASON_WORD = re.compile(r"\b[a-z0-9]+(?:-[a-z0-9]+)*-(?:report|warning|error)\b")
_SOFT_OFFLINE = {"offline", "connecting-to-device"}
_CONTROL = re.compile(r"[\x00-\x1f\x7f]")
PRINTER_TEST = """{{
  NAME "get-printer-attributes"
  OPERATION Get-Printer-Attributes
  GROUP operation-attributes-tag
  ATTR charset attributes-charset utf-8
  ATTR language attributes-natural-language en
  ATTR uri printer-uri $uri
  ATTR keyword requested-attributes {attributes}
}}
"""
JOB_TEST = """{{
  NAME "get-job-attributes"
  OPERATION Get-Job-Attributes
  GROUP operation-attributes-tag
  ATTR charset attributes-charset utf-8
  ATTR language attributes-natural-language en
  ATTR uri printer-uri $uri
  ATTR integer job-id {job_number}
  ATTR keyword requested-attributes {attributes}
}}
"""
PRINTER_ATTRIBUTES = (
    "printer-state,printer-state-reasons,printer-state-message,"
    "printer-is-accepting-jobs"
)
JOB_ATTRIBUTES = (
    "job-state,job-state-reasons,job-printer-state-message,job-printer-state-reasons"
)


@dataclass(frozen=True)
class Status:
    """What IPP says about a printer (or a job): state, reasons, free-text message."""

    state: str = STATE_UNKNOWN
    reasons: tuple[str, ...] = ()
    message: str = ""
    accepting: bool = True
    known: bool = False


def clean_message(text: str) -> str:
    """Printer free text: no control characters, capped."""
    return _CONTROL.sub(" ", text).strip()[:MESSAGE_MAX_CHARS]


def parse_ipptool(text: str) -> dict[str, str]:
    """`name (type) = value` lines of `ipptool -tv` as a dict (last value wins)."""
    values: dict[str, str] = {}
    for line in text.splitlines():
        match = _ATTRIBUTE.match(line)
        if match:
            values[match.group(1)] = match.group(2).strip()
    return values


def _reasons(raw: str) -> tuple[str, ...]:
    return tuple(item for item in raw.split(",") if item and item != "none")


def printer_status(values: dict[str, str]) -> Status:
    """A Status from parsed printer attributes."""
    if "printer-state" not in values:
        return Status()
    return Status(
        state=values["printer-state"],
        reasons=_reasons(values.get("printer-state-reasons", "")),
        message=clean_message(values.get("printer-state-message", "")),
        accepting=values.get("printer-is-accepting-jobs", "true") != "false",
        known=True,
    )


def job_status(values: dict[str, str]) -> Status:
    """A Status from parsed job attributes (the printer's reasons ride along)."""
    if "job-state" not in values:
        return Status()
    reasons = _reasons(values.get("job-printer-state-reasons", ""))
    return Status(
        state=values["job-state"],
        reasons=reasons,
        message=clean_message(values.get("job-printer-state-message", "")),
        known=True,
    )


def describe(status: Status) -> list[Problem]:
    """Plain-English problems, worst first. Offline on an idle printer is only info."""
    found: dict[str, Problem] = {}
    for keyword in status.reasons:
        problem = problem_for(keyword)
        base, _suffix = split_keyword(keyword)
        if base in _SOFT_OFFLINE:
            trouble = status.state == "stopped" or status.state == "processing"
            problem = Problem(
                SEVERITY_ERROR if trouble else SEVERITY_INFO, problem.code, problem.text
            )
        known = found.get(problem.text)
        if known is None or _rank(problem) < _rank(known):
            found[problem.text] = problem
    return sorted(found.values(), key=_rank)


def _rank(problem: Problem) -> int:
    return {SEVERITY_ERROR: 0, "warning": 1, SEVERITY_INFO: 2}[problem.severity]


def queue_state(status: Status, problems: list[Problem]) -> str:
    """idle | printing | stopped | unreachable | unknown for list_printers."""
    if not status.known:
        return STATE_UNKNOWN
    if any(
        item.code == "offline" and item.severity == SEVERITY_ERROR for item in problems
    ):
        return STATE_UNREACHABLE
    return {
        "idle": STATE_IDLE,
        "processing": STATE_PRINTING,
        "stopped": STATE_STOPPED,
    }.get(status.state, STATE_UNKNOWN)


def problem_sentence(problems: list[Problem], message: str) -> str:
    """'<worst sentence> Printer says: <message>' for the observation and the card."""
    serious = [item for item in problems if item.severity != SEVERITY_INFO]
    if not serious:
        return ""
    text = " ".join(item.text for item in serious)
    return f"{text} Printer says: {message}" if message else text


def keywords_from_lpstat(text: str) -> tuple[str, ...]:
    """Reason keywords in any language: `lpstat -l -p` words such as `x-report`."""
    return tuple(dict.fromkeys(_REASON_WORD.findall(text)))


def ipptool_path() -> str:
    """Where `ipptool` is, or an empty string (tests patch this to stay offline)."""
    return shutil.which(IPPTOOL) or ""


def _run(argv: list[str]) -> str:
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=STATUS_TIMEOUT_S,
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def _ipp(queue: str, test: str, spool_dir: Path) -> dict[str, str]:
    tool = ipptool_path()
    if not tool:
        return {}
    spool_dir.mkdir(parents=True, exist_ok=True)
    path = spool_dir / f"status-{queue}.test"
    path.write_text(test, encoding="utf-8")
    try:
        return parse_ipptool(_run([tool, "-tv", f"{IPP_BASE}{queue}", str(path)]))
    finally:
        path.unlink(missing_ok=True)


def fetch_printer_status(queue: str, spool_dir: Path) -> Status:
    """IPP first; without ipptool, the reason words of `lpstat -l -p`."""
    values = _ipp(queue, PRINTER_TEST.format(attributes=PRINTER_ATTRIBUTES), spool_dir)
    if values:
        return printer_status(values)
    words = keywords_from_lpstat(_run([LPSTAT, "-l", "-p", queue]))
    return Status(reasons=words, known=False) if words else Status()


def fetch_job_status(queue: str, job_id: str, spool_dir: Path) -> Status:
    """`get-job-attributes` for `queue-N`; an empty Status when unknown."""
    number = job_id.rsplit("-", 1)[-1]
    if not number.isdigit():
        return Status()
    test = JOB_TEST.format(job_number=number, attributes=JOB_ATTRIBUTES)
    return job_status(_ipp(queue, test, spool_dir))


def fetch_many(queues: list[str], spool_dir: Path) -> dict[str, Status]:
    """Printer statuses in parallel, so a slow printer costs one timeout, not N."""
    if not queues:
        return {}
    with ThreadPoolExecutor(max_workers=len(queues)) as pool:
        results = pool.map(lambda name: fetch_printer_status(name, spool_dir), queues)
    return dict(zip(queues, results, strict=True))
