"""Shared store fixtures for agent tests."""

import os
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from agent_project.confirm import ConfirmationGate
from agent_project.mounts import Mount, Store


def write_png(path: Path) -> None:
    path.write_bytes(b"\x89PNG\r\n\x1a\n")


@pytest.fixture(autouse=True)
def isolated_home(tmp_path_factory, monkeypatch):
    """No test may write settings or chats into the real home folder."""
    from agent_project.consts import AGENTIC_HOME_ENV

    if not os.environ.get(AGENTIC_HOME_ENV):
        monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path_factory.mktemp("home")))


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


@pytest.fixture
def qapp():
    from PySide6.QtWidgets import QApplication

    return QApplication.instance() or QApplication([])


@pytest.fixture
def make_window(qapp, tmp_path: Path, monkeypatch):
    from agent_project.consts import AGENTIC_HOME_ENV
    from agent_project.gui.app import AgenticWindow

    monkeypatch.setenv(AGENTIC_HOME_ENV, str(tmp_path / "home"))
    monkeypatch.chdir(tmp_path)
    windows: list = []

    def build():
        window = AgenticWindow()
        windows.append(window)
        return window

    yield build
    for window in windows:
        window.close()


@pytest.fixture(autouse=True)
def still_motion():
    """Animations jump to their end state in tests, unless a test turns them on."""
    from agent_project.consts import GLASS_INTENSITY_DEFAULT
    from agent_project.gui import motion
    from agent_project.gui.theme import TOKENS, Tokens, apply_glass_intensity

    motion.set_enabled(False)
    motion.set_reduce_motion(False)
    yield
    motion.set_enabled(False)
    apply_glass_intensity(GLASS_INTENSITY_DEFAULT)
    TOKENS.fonts = Tokens().fonts
