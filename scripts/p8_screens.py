"""Offscreen screenshots for prompts 8 and 9 (before/after evidence).

Usage: uv run python scripts/p8_screens.py TAG [item ...]
Writes evidence/p8/<item>-<TAG>.png (g2 g3 g4 g10) and evidence/p9/<item>-<TAG>.png
(g11 g12). Default: g2.
"""

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["AGENTIC_HOME"] = tempfile.mkdtemp()

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from agent_project.gui import motion
from agent_project.gui.app import AgenticWindow
from agent_project.gui.theme import GLASS_QSS

ROOT = Path(__file__).resolve().parent.parent / "evidence"
OUT = ROOT / "p8"
OUT_P9 = ROOT / "p9"
SETTLE_PASSES = 8
WINDOW_SIZE = (1180, 800)
MESSAGE_PAIRS = 8


def settle(app: QApplication) -> None:
    for _ in range(SETTLE_PASSES):
        QThreadPool.globalInstance().waitForDone()
        app.processEvents()


def make_window(app: QApplication) -> AgenticWindow:
    app.setStyleSheet(GLASS_QSS)
    window = AgenticWindow()
    motion.set_enabled(False)
    window.resize(*WINDOW_SIZE)
    window.show()
    settle(app)
    return window


def shot_g2(app: QApplication, tag: str) -> None:
    """Chat text scrolled under the composer, model pill and Share."""
    window = make_window(app)
    for index in range(MESSAGE_PAIRS):
        window._log.add_user(f"Question {index}: how do I print a PNG?")
        window._log.add_agent(
            f"Answer {index}. Open the file, press Print, pick the queue. " * 6
        )
    settle(app)
    bar = window._log.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    settle(app)
    window.grab().save(str(OUT / f"g2-{tag}.png"))


def shot_edges(app: QApplication, tag: str) -> None:
    """Prompt 9: the dissolved edges (g11) and the lighter glass (g12)."""
    window = make_window(app)
    for index in range(MESSAGE_PAIRS):
        window._log.add_user(f"Question {index}: how do I print a PNG?")
        window._log.add_agent(f"Answer {index}. Open the file, pick the queue. " * 6)
    settle(app)
    bar = window._log.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    settle(app)
    OUT_P9.mkdir(parents=True, exist_ok=True)
    window.grab().save(str(OUT_P9 / f"g11-g12-{tag}.png"))


SHOTS = {"g2": shot_g2, "g11": shot_edges, "g12": shot_edges}


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    tag = sys.argv[1] if len(sys.argv) > 1 else "after"
    names = sys.argv[2:] or ["g2"]
    app = QApplication([])
    for name in names:
        SHOTS[name](app, tag)


if __name__ == "__main__":
    main()
