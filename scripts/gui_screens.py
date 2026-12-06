"""Render GUI states offscreen and save PNGs to notes/screens/<phase>/.

Usage: uv run python scripts/gui_screens.py A
The output folder is gitignored. Nothing here talks to a model.
"""

import copy
import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QWidget  # noqa: E402

from agent_project.gui.chat_view import ChatTranscript  # noqa: E402
from agent_project.gui.citations import PreviewDialog  # noqa: E402
from agent_project.gui.style import GLASS_QSS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCREENS = ROOT / "notes" / "screens"
WINDOW_SIZE = (860, 560)
_BACKDROP = QColor("#12151c")

GUESS_SPEC = {
    "state": {"secret": 7, "guess": "", "hint": "Guess a number from 1 to 10"},
    "root": {
        "type": "column",
        "children": [
            {"type": "heading", "text": "Number guess"},
            {"type": "text", "text": "{hint}"},
            {
                "type": "input",
                "bind": "guess",
                "placeholder": "Your guess",
                "on_submit": [
                    {
                        "op": "if",
                        "cond": "int(guess) == secret",
                        "then": [{"op": "set", "key": "hint", "expr": "'Correct!'"}],
                        "else": [
                            {
                                "op": "set",
                                "key": "hint",
                                "expr": "'Higher' if int(guess) < secret else 'Lower'",
                            }
                        ],
                    }
                ],
            },
            {
                "type": "button",
                "label": "New game",
                "style": "primary",
                "on_click": [{"op": "random_int", "key": "secret", "lo": 1, "hi": 10}],
            },
        ],
    },
}


def _transcript() -> ChatTranscript:
    view = ChatTranscript()
    view.setStyleSheet(GLASS_QSS)
    view.resize(*WINDOW_SIZE)
    view.show()
    view.add_user("Make me a number guessing game")
    return view


def _save(view: QWidget, folder: Path, name: str) -> None:
    QApplication.processEvents()
    folder.mkdir(parents=True, exist_ok=True)
    shot = view.grab()
    canvas = QPixmap(shot.size())
    canvas.fill(_BACKDROP)
    painter = QPainter(canvas)
    painter.drawPixmap(0, 0, shot)
    painter.end()
    canvas.save(str(folder / name))
    print(folder / name)


def phase_a(folder: Path) -> None:
    view = _transcript()
    card = view.add_widget("Number guess", GUESS_SPEC)
    _save(view, folder, "widget-guess.png")
    card._toggle.click()
    _save(view, folder, "widget-show-code.png")
    view.close()

    view = _transcript()
    broken = copy.deepcopy(GUESS_SPEC)
    broken["root"]["children"][1]["text"] = "{hint} {missing}"
    view.add_widget("Number guess", broken)
    _save(view, folder, "widget-error-card.png")
    view.close()


def phase_b(folder: Path) -> None:
    view = _transcript()
    view.tooltip_for = lambda virtual: f"(host path shown on hover) {virtual}"
    view.add_agent(
        "I found the notes in these places.",
        cited=["/data", "/notes", "/data/inbox.md", "/corpus/intro.md"],
    )
    _save(view, folder, "citation-chips.png")
    view.close()

    with tempfile.TemporaryDirectory() as tmp:
        sample = Path(tmp) / "inbox.md"
        sample.write_text("Hallway closet: the printer\n", encoding="utf-8")
        dialog = PreviewDialog("/data/inbox.md", sample)
        dialog.setStyleSheet(GLASS_QSS)
        dialog.show()
        _save(dialog, folder, "preview-with-reveal.png")
        dialog.close()


PHASES = {"A": phase_a, "B": phase_b}


def main() -> None:
    phase = (sys.argv[1] if len(sys.argv) > 1 else "A").upper()
    if phase not in PHASES:
        raise SystemExit(f"Unknown phase {phase}. Known: {', '.join(PHASES)}")
    QApplication.instance() or QApplication([])
    PHASES[phase](SCREENS / phase)


if __name__ == "__main__":
    main()
