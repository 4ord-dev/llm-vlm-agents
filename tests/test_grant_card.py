"""The in-chat grant card replaces the modal for sensitive tools."""

from __future__ import annotations

import threading
import time

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QDialog, QLabel

from agent_project.gui.grant_card import GrantCard

_WAIT_S = 5.0
_ACTION = "run_shell"
_SUBJECT = "notes: ls -la"


def _wait_for(qapp, condition) -> None:
    deadline = time.monotonic() + _WAIT_S
    while time.monotonic() < deadline:
        qapp.processEvents()
        if condition():
            return
        time.sleep(0.01)
    raise AssertionError("timed out")


def _ask(window, qapp) -> tuple[list[bool], GrantCard, threading.Thread]:
    """Block a worker in the real `_ask_confirm`, like a running tool does."""
    results: list[bool] = []
    worker = threading.Thread(
        target=lambda: results.append(window._chat._ask_confirm(_ACTION, _SUBJECT))
    )
    worker.start()
    _wait_for(qapp, lambda: bool(window._grant_cards))
    return results, window._grant_cards[0], worker


def _lines(window) -> list[str]:
    return [
        label.text()
        for label in window._log.findChildren(QLabel, "system-line")
        if label.text()
    ]


def test_a_sensitive_tool_shows_a_card_not_a_modal(make_window, monkeypatch) -> None:
    window = make_window()

    def no_modal(*_args) -> int:
        raise AssertionError("modal used")

    monkeypatch.setattr(QDialog, "exec", no_modal)
    window._show_confirm(_ACTION, _SUBJECT, "list files")
    card = window._grant_cards[0]
    assert card.frame.objectName() == "grant-card"
    assert card.allow_button.text() == "Allow once"
    card.block()
    card.deleteLater()


def test_allow_once_runs_the_tool_and_leaves_a_line(make_window, qapp) -> None:
    window = make_window()
    results, card, worker = _ask(window, qapp)
    assert results == []
    card.allow_button.click()
    worker.join(_WAIT_S)
    assert results == [True]
    assert card.line.startswith("You allowed: run_shell")
    assert window._grant_lines == [card.line]
    assert card.note.text() == card.line
    card.deleteLater()


def test_block_does_not_run_the_tool(make_window, qapp) -> None:
    window = make_window()
    results, card, worker = _ask(window, qapp)
    card.block_button.click()
    worker.join(_WAIT_S)
    assert results == [False]
    assert card.line.startswith("You blocked: run_shell")
    card.deleteLater()


def test_stop_blocks_the_open_card_once(make_window, qapp, monkeypatch) -> None:
    window = make_window()
    results, card, worker = _ask(window, qapp)
    monkeypatch.setattr(type(window._chat), "busy", property(lambda _self: True))
    window._stop()
    worker.join(_WAIT_S)
    assert results == [False]
    card.allow_button.click()
    window._stop()
    assert window._grant_lines == [card.line]
    assert card.line.startswith("You blocked")
    card.deleteLater()


def test_a_stored_ukrainian_grant_line_renders_in_english(make_window, qapp) -> None:
    window = make_window()
    allowed = "Ви дозволили: run_shell \u00b7 notes: ls -la"
    window._log.replay(
        [{"goal": "hi", "answer": "ok", "grants": [allowed]}],
        [],
    )
    qapp.processEvents()
    assert "You allowed: run_shell \u00b7 notes: ls -la" in _lines(window)
    blocked = "Ви заборонили: run_shell \u00b7 notes"
    window._log.replay(
        [{"goal": "hi", "answer": "ok", "grants": [blocked]}],
        [],
    )
    qapp.processEvents()
    assert "You blocked: run_shell \u00b7 notes" in _lines(window)
    window.close()


def test_the_line_is_saved_and_replayed(make_window, qapp) -> None:
    window = make_window()
    results, card, worker = _ask(window, qapp)
    card.allow()
    worker.join(_WAIT_S)
    window._active_goal = "list"
    window._save_turn("done", [], [])
    turns = window._chat.session["turns"]
    assert turns[-1]["grants"] == [card.line]
    window._log.replay(turns, [])
    qapp.processEvents()
    assert card.line in _lines(window)
    older = [{"goal": "hi", "answer": "yo"}]
    window._log.replay(older, [])
    qapp.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert _lines(window) == []
