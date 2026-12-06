"""DELIVERABLES.md only lists files that exist and flags that are real."""

import re
from pathlib import Path

from agent_project.__main__ import build_parser

ROOT = Path(__file__).resolve().parent.parent
INDEX = ROOT / "DELIVERABLES.md"
CODE_SPAN = re.compile(r"`([^`]+)`")
COMMAND_PREFIX = "uv run python -m agent_project"
PATH_SUFFIXES = (".md", ".json", ".jsonl", ".py", ".txt", ".png")


def _spans() -> list[str]:
    return CODE_SPAN.findall(INDEX.read_text(encoding="utf-8"))


def _paths() -> list[str]:
    return [
        span
        for span in _spans()
        if not span.startswith(("uv ", "-")) and span.endswith(PATH_SUFFIXES)
    ]


def test_every_listed_path_exists() -> None:
    paths = _paths()
    assert len(paths) >= 20
    missing = [path for path in paths if not (ROOT / path).exists()]
    assert missing == []


def test_every_listed_command_uses_a_real_flag() -> None:
    known = {
        flag
        for action in build_parser()._actions
        for flag in action.option_strings
        if flag.startswith("--")
    }
    commands = [span for span in _spans() if span.startswith(COMMAND_PREFIX)]
    assert commands
    used = {
        flag for command in commands for flag in re.findall(r"--[a-z][a-z-]*", command)
    }
    assert used <= known


def test_every_meeting_is_covered() -> None:
    text = INDEX.read_text(encoding="utf-8")
    for meeting in ("| 1 |", "| 1-2 |", "| 2 |", "| 3 |", "| 4-5 |"):
        assert meeting in text
