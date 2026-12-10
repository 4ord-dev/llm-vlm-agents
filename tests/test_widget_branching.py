"""Models write branches as `set` + cond + then/else; the widget still works."""

from __future__ import annotations

import json

import pytest
from PySide6.QtCore import Qt
from test_gui_widget import _buttons, _key, _snake_card

from agent_project.consts import STATUS_OK, TOOL_WIDGET_HELP
from agent_project.widget_check import validate_spec
from agent_project.widget_help import help_text
from agent_project.widget_normalise import normalise_spec

_SNAKE_TICKS = 20
_START_LENGTH = 3
_MIN_GROWN_LENGTH = _START_LENGTH + 1


def _spec(action: dict) -> dict:
    return {
        "state": {"dir": "left", "n": 0},
        "root": {"type": "button", "label": "go", "on_click": [action]},
    }


def test_plain_value_branch_becomes_a_set_with_a_conditional_expression() -> None:
    raw = _spec(
        {"op": "set", "key": "dir", "cond": "n > 1", "then": "'up'", "else": "'down'"}
    )
    notes: list[str] = []
    fixed = normalise_spec(raw, notes)
    action = fixed["root"]["on_click"][0]
    assert action == {
        "op": "set",
        "key": "dir",
        "expr": "('up') if (n > 1) else ('down')",
    }
    assert notes == ["normalised: set+cond+values \u2192 set with if/else expression"]
    assert validate_spec(raw)[1] == []


def test_a_missing_else_keeps_the_current_value() -> None:
    raw = _spec({"op": "set", "key": "dir", "cond": "n > 1", "then": "'up'"})
    action = normalise_spec(raw)["root"]["on_click"][0]
    assert action["expr"] == "('up') if (n > 1) else (dir)"
    assert validate_spec(raw)[1] == []


def test_action_lists_still_become_an_if() -> None:
    raw = _spec(
        {
            "op": "set",
            "key": "n",
            "cond": "n > 1",
            "then": [{"op": "message", "text": "big"}],
            "else": [],
        }
    )
    assert normalise_spec(raw)["root"]["on_click"][0]["op"] == "if"


def test_widget_help_tick_shows_one_if_from_the_snake_example(store) -> None:
    from agent_project.tools import execute_tool

    text = help_text("tick")
    assert '"op":"if"' in text and '"else"' in text and "cond" in text
    result = execute_tool(store, TOOL_WIDGET_HELP, {"topic": "tick"})
    assert result.status == STATUS_OK
    assert json.loads(result.text)["message"] == text


@pytest.fixture
def manual_snake_clock(monkeypatch):
    """Only _tick() moves the snake. The card's QTimer must not."""
    from agent_project.gui.widget_view import WidgetCard

    start = WidgetCard._start
    after = WidgetCard._after_event

    def _start(self) -> None:
        start(self)
        self._timer.stop()

    def _after_event(self) -> None:
        after(self)
        self._timer.stop()

    from agent_project import widget_runtime

    class _CornerRng:
        """Food always lands in the far corner, never in the snake's way."""

        def randint(self, _lo: int, hi: int) -> int:
            return hi

    original_init = widget_runtime.WidgetRuntime.__init__
    monkeypatch.setattr(
        widget_runtime.WidgetRuntime,
        "__init__",
        lambda self, spec, rng=None: original_init(self, spec, rng or _CornerRng()),
    )
    monkeypatch.setattr(WidgetCard, "_start", _start)
    monkeypatch.setattr(WidgetCard, "_after_event", _after_event)


def _tick(card, times: int) -> None:
    for _ in range(times):
        card._tick()


def test_snake_turns_and_grows_over_twenty_ticks(qapp, manual_snake_clock) -> None:
    card = _snake_card()
    _buttons(card)["Start / Restart"].click()
    state = card.runtime.state
    ticks = 0
    _tick(card, 2)
    ticks += 2
    qapp.sendEvent(card, _key(Qt.Key.Key_Down))
    _tick(card, 1)
    ticks += 1
    head = state["snake"][0]
    state["fr"], state["fc"] = head[0] + 1, head[1]
    _tick(card, 1)
    ticks += 1
    assert len(state["snake"]) == _MIN_GROWN_LENGTH
    assert state["score"] == 1
    _tick(card, 1)
    ticks += 1
    qapp.sendEvent(card, _key(Qt.Key.Key_Left))
    assert (state["dir_r"], state["dir_c"]) == (0, -1)
    _tick(card, _SNAKE_TICKS - ticks)
    assert state["playing"] is True
    assert len(state["snake"]) == _MIN_GROWN_LENGTH
