"""Shared store fixtures for agent tests."""

from pathlib import Path

import pytest

from agent_project.confirm import ConfirmationGate
from agent_project.mounts import Mount, Store


def write_png(path: Path) -> None:
    path.write_bytes(b"\x89PNG\r\n\x1a\n")


@pytest.fixture
def store(tmp_path: Path) -> Store:
    host = tmp_path / "data"
    host.mkdir()
    (host / "inbox.md").write_text(
        "Hallway closet: the printer\n",
        encoding="utf-8",
    )
    write_png(host / "screen.png")
    notes = tmp_path / "notes"
    notes.mkdir()
    return Store([Mount("/data", host), Mount("/notes", notes)])


class OwnerSaysYes(ConfirmationGate):
    """A gate where the owner already allowed everything (single-tool unit tests)."""

    def is_granted(self, action: str, virtual_path: str) -> bool:
        return True


@pytest.fixture
def yes_gate() -> ConfirmationGate:
    return OwnerSaysYes()
