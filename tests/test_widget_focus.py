"""Keyed widgets: focus ring, Esc release, focus kept after a run, key routing."""

from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeyEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from agent_project.gui.widget_view import WidgetCard
from agent_project.widget_help import load_example


def _key(key: Qt.Key) -> QKeyEvent:
    return QKeyEvent(QEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier)


def _snake_card(window) -> WidgetCard:
    card = window._log.add_widget("Snake", load_example("snake"))
    window.resize(900, 700)
    window.show()
    QApplication.processEvents()
    return card


def test_keyed_card_shows_the_play_chip_until_focused(qapp, make_window) -> None:
    window = make_window()
    card = _snake_card(window)
    assert "Esc to release" in card._hint.text()
    assert not card._hint.isHidden()
    card.setFocus()
    assert card._hint.isHidden()


def test_escape_returns_focus_to_the_composer(qapp, make_window) -> None:
    window = make_window()
    card = _snake_card(window)
    card.setFocus()
    card.keyPressEvent(_key(Qt.Key.Key_Escape))
    assert not card.hasFocus()
    assert window._prompt.hasFocus() or window._prompt.isEnabled()


def test_finishing_a_run_keeps_focus_on_a_game(qapp, make_window) -> None:
    window = make_window()
    card = _snake_card(window)
    window._set_busy(True)
    card.setFocus()
    QApplication.processEvents()
    assert QApplication.focusWidget() is card
    window._set_busy(False)
    assert QApplication.focusWidget() is card


def test_arrows_reach_the_last_clicked_game_when_the_composer_is_empty(
    qapp, make_window, monkeypatch
) -> None:
    window = make_window()
    card = _snake_card(window)
    card.setFocus()
    card.runtime.dispatch("root.children[2]", "click")
    window._prompt.setFocus()
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    assert window.eventFilter(window._prompt, _key(Qt.Key.Key_Up)) is True
    assert card.runtime.state["dir_r"] == -1


def test_arrows_stay_in_the_composer_while_typing(
    qapp, make_window, monkeypatch
) -> None:
    window = make_window()
    card = _snake_card(window)
    card.setFocus()
    window._prompt.setPlainText("hello")
    window._prompt.setFocus()
    monkeypatch.setattr(QApplication, "activeWindow", staticmethod(lambda: window))
    assert window.eventFilter(window._prompt, _key(Qt.Key.Key_Up)) is False
    assert card.runtime.state["dir_r"] == 0


SNAKE_INTERVAL_MS = 200
SNAKE_GRID = 12
SNAKE_START_COLUMN = 5


def _start_snake(window, qapp) -> WidgetCard:
    from PySide6.QtWidgets import QPushButton

    card = _snake_card(window)
    start = next(
        b for b in card.findChildren(QPushButton) if b.text() == "Start / Restart"
    )
    start.click()
    return card


def test_a_snake_survives_half_the_grid_without_keys(qapp, make_window) -> None:
    window = make_window()
    card = _start_snake(window, qapp)
    card._timer.stop()
    state = card.runtime.state
    for _ in range(SNAKE_GRID // 2):
        card._tick()
    assert state["playing"] is True
    assert state["snake"][0][1] == SNAKE_START_COLUMN + SNAKE_GRID // 2


def test_a_key_turns_the_snake_before_the_next_tick(qapp, make_window) -> None:
    window = make_window()
    card = _start_snake(window, qapp)
    state = card.runtime.state
    assert WidgetCard.route_key(_key(Qt.Key.Key_Down)) is True
    assert (state["dir_r"], state["dir_c"]) == (1, 0)


def test_start_focuses_the_card_and_runs_one_runtime(
    qapp, make_window, monkeypatch
) -> None:
    from agent_project.gui import widget_view

    built: list[object] = []
    real = widget_view.WidgetRuntime
    monkeypatch.setattr(
        widget_view,
        "WidgetRuntime",
        lambda spec: built.append(spec) or real(spec),
    )
    window = make_window()
    card = _start_snake(window, qapp)
    assert QApplication.focusWidget() is card
    assert card._timer.isActive()
    window._log.add_agent("another message")
    QTest.qWait(SNAKE_INTERVAL_MS)
    assert len(built) == 1


def test_the_faded_transcript_shows_the_snake_moving(qapp, make_window) -> None:
    window = make_window()
    window._fade.set_active(True)
    card = _snake_card(window)
    window._stack.setCurrentWidget(window._log)
    QTest.qWait(SNAKE_INTERVAL_MS)
    before = window._log.grab().toImage()
    from PySide6.QtWidgets import QPushButton

    next(
        b for b in card.findChildren(QPushButton) if b.text() == "Start / Restart"
    ).click()
    QTest.qWait(2 * SNAKE_INTERVAL_MS)
    assert window._log.grab().toImage() != before
