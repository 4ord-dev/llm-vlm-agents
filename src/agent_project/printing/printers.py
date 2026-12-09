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
    STATE_DISABLED,
    STATE_IDLE,
    STATE_PRINTING,
    STATE_UNKNOWN,
)

_PRINTER_LINE = "printer "
_DESCRIPTION = "Description:"
_LOCATION = "Location:"
_STATE_WORDS = (
    ("is idle", STATE_IDLE),
    ("now printing", STATE_PRINTING),
    ("disabled", STATE_DISABLED),
)


@dataclass(frozen=True)
class Printer:
    """One CUPS queue."""

    name: str
    display_name: str
    is_default: bool
    state: str
    location: str

    def public(self) -> dict[str, object]:
        return {
            "name": self.name,
            "display_name": self.display_name,
            "is_default": self.is_default,
            "state": self.state,
            "location": self.location,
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
            state = next(
                (value for word, value in _STATE_WORDS if word in line), STATE_UNKNOWN
            )
            queues[current] = {"state": state, "description": "", "location": ""}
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
    printers = [
        Printer(
            name=name,
            display_name=queues.get(name, {}).get("description")
            or name.replace("_", " "),
            is_default=name == default,
            state=queues.get(name, {}).get("state", STATE_UNKNOWN),
            location=queues.get(name, {}).get("location", ""),
        )
        for name in names
    ]
    return sorted(printers, key=lambda item: not item.is_default)
