"""Spec widgets are native Qt controls; errors become a card, never a black box."""

import copy
import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QWheelEvent  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QLineEdit,
    QPushButton,
)
from widget_fixtures import GUESS_SPEC  # noqa: E402

from agent_project.gui.chat_view import ChatTranscript  # noqa: E402
from agent_project.gui.widget_view import NoWheelSlider, WidgetCard  # noqa: E402


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def _buttons(card: WidgetCard) -> dict[str, QPushButton]:
    return {item.text(): item for item in card.findChildren(QPushButton)}


def test_card_renders_native_controls(qapp):
    card = WidgetCard("Guess", GUESS_SPEC)
    assert not card.has_error
    assert card.findChild(QLineEdit) is not None
    assert "New game" in _buttons(card)


def test_enter_in_input_runs_actions(qapp):
    card = WidgetCard("Guess", GUESS_SPEC)
    field = card.findChild(QLineEdit)
    field.setText("3")
    field.textEdited.emit("3")
    field.returnPressed.emit()
    assert card.runtime.state["hint"] == "Higher"
    assert card.runtime.state["tries"] == 1


def test_button_click_updates_state(qapp):
    card = WidgetCard("Guess", GUESS_SPEC)
    _buttons(card)["New game"].click()
    assert 1 <= card.runtime.state["secret"] <= 10


def test_invalid_spec_shows_error_card_with_fix(qapp):
    bad = copy.deepcopy(GUESS_SPEC)
    bad["root"]["children"][0]["text"] = "{nope}"
    card = WidgetCard("Broken", bad)
    assert card.has_error
    asked: list[str] = []
    card.fix_requested.connect(asked.append)
    _buttons(card)["Ask agent to fix"].click()
    assert asked and asked[0].startswith("The widget 'Broken' failed:")
    assert asked[0].endswith("Fix the spec.")


def test_retry_rebuilds_the_widget(qapp):
    card = WidgetCard("Guess", GUESS_SPEC)
    card._show_error("boom")
    assert card.has_error
    _buttons(card)["Retry"].click()
    qapp.processEvents()
    assert not card.has_error
    assert card.runtime.state["tries"] == 0


def test_runtime_error_after_click_becomes_card(qapp):
    spec = {
        "state": {"n": 0},
        "root": {
            "type": "button",
            "label": "x",
            "on_click": [{"op": "set", "key": "n", "expr": "1 // n"}],
        },
    }
    card = WidgetCard("Div", spec)
    assert card.has_error


def test_show_code_is_pretty_json(qapp):
    card = WidgetCard("Guess", GUESS_SPEC)
    card._toggle.click()
    assert card._code.toPlainText().startswith('{\n  "state"')


def test_slider_ignores_the_wheel(qapp):
    slider = NoWheelSlider(Qt.Orientation.Horizontal)
    point = QPointF(5, 5)
    event = QWheelEvent(
        point,
        point,
        QPoint(0, 0),
        QPoint(0, -120),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.NoModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(slider, event)
    assert not event.isAccepted()


def test_replay_spec_and_legacy_entries(qapp):
    view = ChatTranscript()
    turns = [
        {
            "goal": "play",
            "answer": "ok",
            "interactive": [
                {"title": "Guess", "spec": GUESS_SPEC},
                {"title": "Old", "code": "class Interactive: pass"},
            ],
        }
    ]
    view.replay(turns, [])
    assert len(view.findChildren(WidgetCard)) == 1
    from agent_project.gui.legacy_widget import LegacyWidgetCard

    legacy = view.findChildren(LegacyWidgetCard)
    assert len(legacy) == 1
    assert not legacy[0]._code.isVisible()


def _key(key: Qt.Key, text: str = "") -> object:
    from PySide6.QtGui import QKeyEvent

    return QKeyEvent(
        QKeyEvent.Type.KeyPress, key, Qt.KeyboardModifier.NoModifier, text
    )


def _snake_card() -> WidgetCard:
    from agent_project.widget_help import load_example

    card = WidgetCard("Snake", load_example("snake"))
    card.show()
    return card


def test_snake_renders_styled_cells_without_stealing_focus(qapp):
    from PySide6.QtWidgets import QLabel

    card = _snake_card()
    assert not card.has_error
    styles = [
        label.property("cellStyle")
        for label in card.findChildren(QLabel)
        if label.property("cellStyle")
    ]
    assert styles.count("snake") == 3
    assert styles.count("food") == 1
    stage_buttons = card._stage.findChildren(QPushButton)
    assert stage_buttons
    assert all(b.focusPolicy() == Qt.FocusPolicy.NoFocus for b in stage_buttons)
    assert not card._hint.isHidden()


def test_snake_plays_with_the_timer_and_arrow_keys(qapp):
    card = _snake_card()
    _buttons(card)["Start / Restart"].click()
    runtime = card.runtime
    head = list(runtime.state["snake"][0])
    card._tick()
    card._tick()
    assert runtime.state["snake"][0] == [head[0], head[1] + 2]
    qapp.sendEvent(card, _key(Qt.Key.Key_Down))
    card._tick()
    assert runtime.state["snake"][0] == [head[0] + 1, head[1] + 2]


def test_snake_game_over_stops_the_timer_and_shows_the_message(qapp):
    card = _snake_card()
    _buttons(card)["Start / Restart"].click()
    runtime = card.runtime
    runtime.state["snake"] = [[0, 5], [1, 5], [2, 5]]
    runtime.state["dir_r"], runtime.state["dir_c"] = -1, 0
    card._tick()
    assert not card._timer.isActive()
    assert "Game over" in card._message.text()
    _buttons(card)["Start / Restart"].click()
    assert card._timer.isActive()


def test_hidden_card_does_not_tick(qapp):
    card = _snake_card()
    _buttons(card)["Start / Restart"].click()
    before = list(card.runtime.state["snake"])
    card.hide()
    card._tick()
    assert card.runtime.state["snake"] == before
    assert not card._timer.isActive()
