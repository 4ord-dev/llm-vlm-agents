"""CUPS queues through `lpstat`. Output is never parsed by words: macOS CUPS ignores
the C locale and answers in the system language."""

from __future__ import annotations

import os
import shutil
import subprocess
from dataclasses import dataclass

from agent_project.printing.constants import (
    COMMAND_TIMEOUT_S,
    LOCALE_ENV,
    LPSTAT,
)
from agent_project.printing.reasons import SEVERITY_INFO
from agent_project.printing.spool import print_spool
from agent_project.printing.status import (
    Status,
    describe,
    fetch_many,
    queue_state,
)

_PRINTER_LINE = "printer "
_DESCRIPTION = "Description:"
_LOCATION = "Location:"


@dataclass(frozen=True)
class Printer:
    """One CUPS queue."""

    name: str
    display_name: str
    is_default: bool
    state: str
    location: str
    problems: tuple[str, ...] = ()
    message: str = ""

    def public(self) -> dict[str, object]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "is_default": self.is_default,
            "state": self.state,
            "location": self.location,
            "problems": list(self.problems),
            "message": self.message,
        }


def lp_available() -> bool:
    """True when the `lp` and `lpstat` commands exist on this system."""
    return bool(shutil.which(LPSTAT))


def command_env() -> dict[str, str]:
    """The environment for every CUPS command (C locale; macOS ignores it)."""
    return {**os.environ, **LOCALE_ENV}


def _lpstat(*args: str) -> str:
    try:
        done = subprocess.run(
            [LPSTAT, *args],
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_S,
            env=command_env(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout


def parse_default(text: str) -> str:
    """The default queue from `lpstat -d` in any language: text after the last colon."""
    for line in text.splitlines():
        if ":" in line:
            return line.rsplit(":", 1)[1].strip()
    return ""


def parse_queues(text: str) -> dict[str, dict[str, str]]:
    """State, description and location per queue from `lpstat -l -p`."""
    queues: dict[str, dict[str, str]] = {}
    current = ""
    for line in text.splitlines():
        if line.startswith(_PRINTER_LINE):
            current = line.split()[1]
            queues[current] = {"description": "", "location": ""}
            continue
        stripped = line.strip()
        if current and stripped.startswith(_DESCRIPTION):
            queues[current]["description"] = stripped.removeprefix(_DESCRIPTION).strip()
        elif current and stripped.startswith(_LOCATION):
            queues[current]["location"] = stripped.removeprefix(_LOCATION).strip()
    return queues


def list_printers() -> list[Printer]:
    """Every queue; the default first. Empty when CUPS is missing or has none."""
    if not lp_available():
        return []
    names = [line.strip() for line in _lpstat("-e").splitlines() if line.strip()]
    default = parse_default(_lpstat("-d"))
    queues = parse_queues(_lpstat("-l", "-p"))
    statuses = fetch_many(names, print_spool().root)
    printers = [
        _printer(name, default, queues.get(name, {}), statuses[name]) for name in names
    ]
    return sorted(printers, key=lambda item: not item.is_default)


def _printer(name: str, default: str, queue: dict[str, str], status: Status) -> Printer:
    problems = describe(status)
    serious = tuple(item.text for item in problems if item.severity != SEVERITY_INFO)
    return Printer(
        name=name,
        display_name=queue.get("description") or name.replace("_", " "),
        is_default=name == default,
        state=queue_state(status, problems),
        location=queue.get("location", ""),
        problems=serious,
        message=status.message,
    )
