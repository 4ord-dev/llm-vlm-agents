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
from agent_project.gui.theme import GLASS_QSS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
SCREENS = ROOT / "notes" / "screens"
WINDOW_SIZE = (860, 560)
SETTLE_PASSES = 5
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


def _window(home: Path):
    """A window on an empty home and a folder without .env, so defaults show."""
    from agent_project.consts import AGENTIC_HOME_ENV
    from agent_project.gui.app import AgenticWindow

    QApplication.instance().setStyleSheet(GLASS_QSS)
    os.environ[AGENTIC_HOME_ENV] = str(home / "home")
    os.chdir(home)
    window = AgenticWindow()
    window.resize(1180, 760)
    window.show()
    return window


def _grab(window: QWidget, overlay: QWidget | None = None, anchor=None) -> QPixmap:
    """Window pixels with an optional popup painted on top at `anchor`."""
    for _ in range(SETTLE_PASSES):
        QApplication.processEvents()
    shot = window.grab()
    if overlay is None:
        return shot
    overlay.ensurePolished()
    overlay.adjustSize()
    painter = QPainter(shot)
    painter.drawPixmap(anchor, overlay.grab())
    painter.end()
    return shot


def _store(shot: QPixmap, folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    shot.save(str(folder / name))
    print(folder / name)


def _seed_chats(window) -> None:
    from agent_project.session import empty_session, save_chat

    for title in ("Printer in the hallway", "Ship board CARD-042", "Weekly notes"):
        chat = empty_session()
        chat["turns"] = [{"goal": title, "answer": "ok"}]
        save_chat(chat, window._chat.chats_root)
    window._reload_chats()


def phase_d(folder: Path) -> None:
    from PySide6.QtCore import QPoint

    from agent_project.board_image import write_desk_images
    from agent_project.gui.confirm_dialog import ConfirmDialog
    from agent_project.gui.settings_dialog import SettingsDialog

    with tempfile.TemporaryDirectory() as tmp:
        home = Path(tmp)
        images = write_desk_images(home / "images")
        window = _window(home)
        _seed_chats(window)
        _store(_grab(window), folder, "empty-state.png")

        previews = [(f"/data/{name}", path) for name, path in list(images.items())[:2]]
        window._log.add_user("What do these two boards say?", previews)
        window._log.tooltip_for = lambda virtual: virtual
        window._log.add_agent(
            "The first board says **SHIP** for CARD-042. The second one says HOLD.",
            cited=["/data/board-ship.png", "/data/board-hold.png"],
            fields=["status", "ticket"],
        )
        _store(_grab(window), folder, "conversation-attachments.png")

        panel = window._log.add_activity()
        panel.add_calls(["inspect_image", "record_image_facts"])
        panel.finish_call("inspect_image", {"path": "/data/board-ship.png"}, "{}")
        panel.refresh(3.0, 2)
        window._set_busy(True)
        _store(_grab(window), folder, "running-steps.png")
        window._set_busy(False)
        panel.finish(3, 4.0)
        _store(_grab(window), folder, "finished-collapsed.png")

        window._log.add_widget("Number guess", GUESS_SPEC)
        _store(_grab(window), folder, "widget-guess.png")

        window._log.add_error("Could not reach the model endpoint.", True)
        _store(_grab(window), folder, "error-card.png")

        pill = window._topbar.model_pill
        menu = pill.build_menu()
        anchor = pill.mapTo(window, pill.rect().bottomLeft())
        _store(_grab(window, menu, anchor), folder, "model-pill-menu.png")

        settings = window._chat.settings
        settings.provider = "local"
        settings.local_model = "local-gguf"
        dialog = SettingsDialog(settings)
        dialog.show()
        QApplication.processEvents()
        _store(dialog.grab(), folder, "settings-local-provider.png")
        dialog.close()

        confirm = ConfirmDialog(
            "delete_file", "/data/preferences.txt", "Delete the preferences file."
        )
        confirm.show()
        QApplication.processEvents()
        _store(confirm.grab(), folder, "confirm-delete.png")
        confirm.close()

        first_id = window._chat_list.chat_ids()[0]
        listing = window._chat_list
        context = listing.context_menu(first_id)
        spot = listing.mapTo(window, QPoint(40, 140))
        _store(_grab(window, context, spot), folder, "chat-list-panel.png")

        window.resize(900, 640)
        _store(_grab(window), folder, "narrow-900px.png")
        window.close()


PHASES = {"A": phase_a, "B": phase_b, "D": phase_d}


def main() -> None:
    phase = (sys.argv[1] if len(sys.argv) > 1 else "A").upper()
    if phase not in PHASES:
        raise SystemExit(f"Unknown phase {phase}. Known: {', '.join(PHASES)}")
    QApplication.instance() or QApplication([])
    PHASES[phase](SCREENS / phase)


if __name__ == "__main__":
    main()
