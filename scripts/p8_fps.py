"""Offscreen frame timing of the movement animations (prompt 8, G6).

Usage: uv run python scripts/p8_fps.py
Counts how often each QVariantAnimation steps and the longest gap between
steps (which includes the layout and paint work of the previous step).
Offscreen has no vsync, so frames are timer-driven: compare runs, not hardware.
"""

import os
import tempfile
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["AGENTIC_HOME"] = tempfile.mkdtemp()

from PySide6.QtCore import QThreadPool, QVariantAnimation
from PySide6.QtWidgets import QApplication, QDialog

from agent_project.gui import motion
from agent_project.gui.app import AgenticWindow
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.theme import GLASS_QSS

MESSAGE_PAIRS = 12
SETTLE_PASSES = 8
RUN_SECONDS = 0.7
MS = 1000
FRAME_BUDGET_MS = 25
runs: list[list[float]] = []


class Probe(QVariantAnimation):
    """Records the time of every step."""

    def __init__(self, *args) -> None:
        super().__init__(*args)
        self.stamps: list[float] = []
        runs.append(self.stamps)
        self.valueChanged.connect(lambda _v: self.stamps.append(time.perf_counter()))


motion.QVariantAnimation = Probe


def settle(app) -> None:
    for _ in range(SETTLE_PASSES):
        QThreadPool.globalInstance().waitForDone()
        app.processEvents()


def spin(app, seconds: float = RUN_SECONDS) -> None:
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        app.processEvents()


def report(label: str, start: int) -> None:
    gaps: list[float] = []
    frames = 0
    for stamps in runs[start:]:
        frames += len(stamps)
        gaps += [(b - a) * MS for a, b in zip(stamps, stamps[1:], strict=False)]
    span = sum(gaps) / MS or 1e-9
    worst = max(gaps, default=0.0)
    over = sum(1 for gap in gaps if gap > FRAME_BUDGET_MS)
    print(
        f"{label:28} {frames:4d} frames {len(gaps) / span:5.0f} fps "
        f"worst {worst:6.1f} ms  >25ms: {over}"
    )


def main() -> None:
    app = QApplication([])
    app.setStyleSheet(GLASS_QSS)
    motion.set_enabled(True)
    window = AgenticWindow()
    motion.set_enabled(True)
    window.resize(1180, 800)
    window.show()
    settle(app)
    for index in range(MESSAGE_PAIRS):
        window._log.add_user(f"Question {index}: how do I print a PNG?")
        window._log.add_agent(f"Answer {index}. Open the file, press Print. " * 8)
    settle(app)
    spin(app)
    for opening in (False, True):
        start = len(runs)
        window._shell.set_open(opening)
        spin(app)
        report("side panel " + ("open" if opening else "close"), start)
    start = len(runs)
    window._log.add_user("A brand new message")
    spin(app)
    report("new message rise", start)
    start = len(runs)
    dialog = SettingsDialog(window._chat.settings, window)
    dialog.open()
    spin(app)
    report("settings open", start)
    dialog.done(QDialog.DialogCode.Rejected)


main()
