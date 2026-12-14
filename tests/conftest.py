"""Shared store fixtures for agent tests."""

import os
import stat
from pathlib import Path

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from agent_project.confirm import ConfirmationGate
from agent_project.mounts import Mount, Store


def write_png(path: Path) -> None:
    path.write_bytes(b"\x89PNG\r\n\x1a\n")


@pytest.fixture(autouse=True)
def clear_folder_events():
    """A previous test's tree must not refresh this test's folders."""
    from agent_project.files.save import path_moves, path_removals
    from agent_project.files.tree import folder_changes

    folder_changes().clear()
    path_moves().clear()
    path_removals().clear()
    yield
    folder_changes().clear()
    path_moves().clear()
    path_removals().clear()


@pytest.fixture(autouse=True)
def close_leftover_windows():
    """A closed window is still alive. Drop every top-level after the test."""
    yield
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    if app is None:
        return
    for widget in app.topLevelWidgets():
        widget.close()
        widget.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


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
    trash = tmp_path / "trash"
    trash.mkdir()
    return Store(
        [
            Mount("/data", host),
            Mount("/notes", notes),
            Mount("/trash", trash),
        ]
    )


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
    from PySide6.QtCore import QCoreApplication, QEvent

    for window in windows:
        # An edited file would make close() ask Save all / Discard / Cancel.
        for virtual in window._unsaved.unsaved():
            window._unsaved.revert(virtual)
        window.close()
        window.deleteLater()
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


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


FAKE_LPSTAT = """#!/bin/sh
if [ "$LC_ALL" = "C" ]; then
  case "$*" in
    "-e") printf 'Canon_iR\\nRICOH_Aficio_MP_161\\n' ;;
    "-d") echo 'system default destination: RICOH_Aficio_MP_161' ;;
    "-l -p")
      printf 'printer Canon_iR is idle.  enabled since Mon Dec 8\\n'
      printf '\\tDescription: Canon iR-ADV 4725\\n\\tLocation: Floor 2\\n'
      printf 'printer RICOH_Aficio_MP_161 is idle.  enabled since Mon Dec 8\\n'
      printf '\\tDescription: RICOH Aficio MP 161\\n\\tLocation: Front desk\\n' ;;
  esac
else
  echo 'принтер Canon_iR простоює'
fi
"""
FAKE_LP = """#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_LP_ARGV"
echo 'request id is RICOH_Aficio_MP_161-42 (1 file(s))'
"""


_CUPS_STUB = "#!/bin/sh\nexit 1\n"
_CUPS_NAMES = ("lp", "lpstat", "cancel", "ipptool")


@pytest.fixture(scope="session")
def cups_block_bin(tmp_path_factory) -> Path:
    """Failing lp, lpstat, cancel and ipptool. Tests must not touch real CUPS."""
    bin_dir = tmp_path_factory.mktemp("no-cups")
    for name in _CUPS_NAMES:
        script = bin_dir / name
        script.write_text(_CUPS_STUB, encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
    return bin_dir


@pytest.fixture(autouse=True)
def block_real_cups(cups_block_bin: Path, monkeypatch):
    path = os.environ.get("PATH", "")
    monkeypatch.setenv("PATH", f"{cups_block_bin}{os.pathsep}{path}")


@pytest.fixture
def fake_cups(tmp_path: Path, monkeypatch) -> Path:
    """Fake `lp` and `lpstat` first on PATH; the argv of `lp` lands in the file."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("lpstat", FAKE_LPSTAT), ("lp", FAKE_LP)):
        script = bin_dir / name
        script.write_text(body, encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
    argv = tmp_path / "lp-argv.txt"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LP_ARGV", str(argv))
    return argv


@pytest.fixture
def checks(tmp_path: Path):
    from agent_project.policy import PolicyState
    from agent_project.printing.context import PrintContext
    from agent_project.printing.spool import PrintSpool

    spool = PrintSpool(tmp_path / "spool")
    spool.root.mkdir()
    return PolicyState(require_inspect=False, printing=PrintContext(spool, "ask"))


@pytest.fixture(autouse=True)
def no_real_ipptool(monkeypatch) -> None:
    """Tests never talk to the real CUPS over IPP; they opt in with a fake."""
    import agent_project.printing.status as status

    monkeypatch.setattr(status, "ipptool_path", lambda: "")
