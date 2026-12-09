"""Measure one panel slide at double density. Run by `test_slide_cost.py`."""

import json
import os
import statistics
import tempfile
import time

os.environ["QT_QPA_PLATFORM"] = "offscreen"
os.environ["QT_SCALE_FACTOR"] = "2"
os.environ["AGENTIC_HOME"] = tempfile.mkdtemp()

from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project.consts import AGENTIC_HOME_ENV  # noqa: E402
from agent_project.gui import backdrop  # noqa: E402
from agent_project.gui.app import AgenticWindow  # noqa: E402
from agent_project.gui.theme import TOKENS  # noqa: E402

BUBBLE_PAIRS = 25
STEPS = 21


def main() -> None:
    os.environ[AGENTIC_HOME_ENV] = tempfile.mkdtemp()
    app = QApplication([])
    window = AgenticWindow()
    window.resize(TOKENS.layout.window_width, TOKENS.layout.window_height)
    window.show()
    app.processEvents()
    for index in range(BUBBLE_PAIRS):
        window._log.add_user(f"question {index} " * 8)
        window._log.add_agent(f"answer {index} " * 12)
    app.processEvents()
    window._column.relayout()
    app.processEvents()
    builds_before = backdrop.builds()
    costs = []
    shell = window._shell
    shell.hold_blur(True)
    for step in range(STEPS):
        started = time.perf_counter()
        shell._set_reveal(1.0 - step / (STEPS - 1))
        app.processEvents()
        costs.append((time.perf_counter() - started) * 1000)
    shell._finish()
    print(
        json.dumps(
            {
                "median": statistics.median(costs),
                "max": max(costs),
                "builds": backdrop.builds() - builds_before,
            }
        )
    )


main()
