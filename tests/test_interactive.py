"""Chat widgets from agent code. The source stays hidden until Show code."""

import asyncio
import json

from textual.app import App, ComposeResult
from textual.widgets import Static

from agent_project.consts import (
    MOUSE_RIGHT_BUTTON,
    SHOW_CODE_LABEL,
    STATUS_INVALID,
    STATUS_OK,
    TOOL_SHOW_INTERACTIVE,
)
from agent_project.interactive import reset_interactive_count
from agent_project.tools import execute_tool
from agent_project.tui import RunTurn

_WIDGET = """
from textual.widget import Widget
from textual.widgets import Button, Static

class Interactive(Widget):
    def compose(self):
        yield Static("0", id="display")
        yield Button("1", id="digit")

    def on_button_pressed(self, event):
        if event.button.id == "digit":
            self.query_one("#display", Static).update("1")
"""


class _Host(App[None]):
    CSS = """
    .hidden { display: none; }
    .interactive-slot { height: auto; }
    """

    def compose(self) -> ComposeResult:
        yield RunTurn(
            "calculator",
            snapshot={
                "answer": "Press 1.",
                "interactive": [{"title": "Add one", "code": _WIDGET}],
                "events": [],
                "tools": [],
                "steps": 1,
                "cost_usd": 0,
                "elapsed_s": 0.2,
                "cited": [],
            },
        )


def _payload(observation) -> dict:
    return json.loads(observation.text)


def test_show_interactive_hides_the_source_from_the_model(store) -> None:
    reset_interactive_count()
    ready = execute_tool(
        store,
        TOOL_SHOW_INTERACTIVE,
        {"title": "Add one", "code": _WIDGET},
    )
    body = _payload(ready)
    assert body["status"] == STATUS_OK
    assert "class Interactive" not in ready.text

    blocked = execute_tool(
        store,
        TOOL_SHOW_INTERACTIVE,
        {
            "title": "Files",
            "code": (
                "import os\n"
                "from textual.widget import Widget\n"
                "class Interactive(Widget):\n"
                "    pass\n"
            ),
        },
    )
    assert _payload(blocked)["status"] == STATUS_INVALID
    reset_interactive_count()


_CALC = """
from textual.containers import Horizontal, Vertical
from textual.widgets import Button, Label

class CalculatorWidget(Vertical):
    def compose(self):
        yield Label("0", id="display")
        yield Horizontal(
            Button("1", id="1"),
            Button("+", id="+"),
            Button("2", id="2"),
            Button("=", id="="),
        )

    def on_button_pressed(self, event):
        display = self.query_one("#display", Label)
        current_text = display.renderable
        if event.button.id == "=":
            try:
                display.update(str(eval(str(current_text))))
            except Exception:
                display.update("Error")
            return
        if current_text == "0":
            display.update(event.button.id)
            return
        display.update(f"{current_text}{event.button.id}")
"""


class _CalcHost(App[None]):
    def compose(self) -> ComposeResult:
        yield RunTurn(
            "calculator",
            snapshot={
                "answer": "Use the buttons.",
                "interactive": [{"title": "Calculator", "code": _CALC}],
                "events": [],
                "tools": [],
                "steps": 1,
                "cost_usd": 0,
                "elapsed_s": 0.2,
                "cited": [],
            },
        )


def test_chat_widget_starts_hidden_and_accepts_a_click() -> None:
    app = _Host()

    async def scenario() -> None:
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            code = app.query_one(".interactive-code", Static)
            assert code.display is False
            await pilot.click(".show-code")
            await pilot.pause()
            assert code.display is True
            assert "class Interactive" in str(code.render())
            await pilot.click("#digit")
            await pilot.pause()
            assert "1" in str(app.query_one("#display", Static).render())
            await pilot.click(".show-code")
            await pilot.pause()
            assert code.display is False
            assert app.query_one(".show-code").label == "Show code"

    asyncio.run(scenario())


def test_model_calculator_code_is_clickable() -> None:
    app = _ModelCalc()

    async def scenario() -> None:
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            await _press(pilot, app, "1")
            await _press(pilot, app, "+")
            await _press(pilot, app, "2")
            await _press(pilot, app, "=")
            shown = str(app.query_one("#display", Static).render())
            assert "3" in shown

    asyncio.run(scenario())


def test_widget_display_name_and_right_click_reload() -> None:
    app = _DisplayHost()

    async def scenario() -> None:
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            await pilot.click("#digit")
            await pilot.pause()
            assert "1" in str(app.query_one("#display", Static).render())
            await pilot.click(".interactive-title", button=MOUSE_RIGHT_BUTTON)
            await pilot.pause()
            assert "1" in str(app.query_one("#display", Static).render())
            await pilot.click(".refresh-widget")
            await pilot.pause()
            assert "0" in str(app.query_one("#display", Static).render())

    asyncio.run(scenario())


_DISPLAY_CODE = """
from textual.widget import Widget
from textual.widgets import Button, Static

class Interactive(Widget):
    def compose(self):
        self.display = Static("0", id="display")
        yield self.display
        yield Button("1", id="digit")

    def on_button_pressed(self, event):
        if event.button.id == "digit":
            self.display.update("1")
"""


class _DisplayHost(App[None]):
    def compose(self) -> ComposeResult:
        yield RunTurn(
            "calculator",
            snapshot={
                "answer": "Press 1.",
                "interactive": [
                    {"title": "Interactive Calculator", "code": _DISPLAY_CODE}
                ],
                "events": [],
                "tools": [],
                "steps": 1,
                "cost_usd": 0,
                "elapsed_s": 0.2,
                "cited": [],
            },
        )


_MODEL_CALC = """
from textual.widget import Static
from textual.containers import Vertical, Horizontal
from textual.widgets import Button

class Calculator(Static):
    def __init__(self):
        super().__init__()
        self.expression = ""

    def compose(self):
        yield Static("0", id="display")
        with Vertical():
            with Horizontal():
                yield Button("1", id="1")
                yield Button("+", id="+")
                yield Button("2", id="2")
                yield Button("=", id="=")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        display = self.query_one("#display", Static)
        label = event.button.label
        if label == "C":
            self.expression = ""
            display.update("0")
        elif label == "=":
            try:
                self.expression = str(eval(self.expression))
                display.update(self.expression)
            except Exception:
                self.expression = ""
                display.update("Error")
        else:
            if self.expression == "" and label not in "+-*/":
                self.expression = label
            else:
                self.expression += label
            display.update(self.expression)
"""


class _ModelCalc(App[None]):
    def compose(self) -> ComposeResult:
        yield RunTurn(
            "calculator",
            snapshot={
                "answer": "Use the buttons.",
                "interactive": [{"title": "Calculator", "code": _MODEL_CALC}],
                "events": [],
                "tools": [],
                "steps": 1,
                "cost_usd": 0,
                "elapsed_s": 0.2,
                "cited": [],
            },
        )


async def _press(pilot, app: App[None], label: str) -> None:
    from textual.widgets import Button

    for button in app.query(Button):
        if str(button.label) == label:
            await pilot.click(button)
            await pilot.pause()
            return
    raise AssertionError(label)


_ROW_CODE = """
from textual.widget import Widget
from textual.containers import Vertical, Horizontal
from textual.widgets import Button, Static, Label

class Interactive(Widget):
    def compose(self):
        yield Vertical(
            Label("Calculator", id="title"),
            Static("0", id="display"),
            Horizontal(
                Button("7", id="7"), Button("8", id="8"), Button("9", id="9"),
                Button("/", id="op_div"),
                Button("4", id="4"), Button("5", id="5"), Button("6", id="6"),
                Button("*", id="op_mul"),
                Button("1", id="1"), Button("2", id="2"), Button("3", id="3"),
                Button("-", id="op_sub"),
                Button("C", id="clear"), Button("0", id="0"),
                Button("=", id="equal"), Button("+", id="op_add"),
            ),
            id="calc_container",
        )
"""


class _RowHost(App[None]):
    def compose(self) -> ComposeResult:
        yield RunTurn(
            "calculator",
            snapshot={
                "answer": "Use the buttons.",
                "interactive": [{"title": "Interactive Calculator", "code": _ROW_CODE}],
                "events": [],
                "tools": [],
                "steps": 1,
                "cost_usd": 0,
                "elapsed_s": 0.2,
                "cited": [],
            },
        )


def test_calculator_row_stays_horizontal_and_show_code_has_text() -> None:
    app = _RowHost()

    async def scenario() -> None:
        async with app.run_test(size=(100, 40)) as pilot:
            await pilot.pause()
            seven = _labeled(app, "7")
            plus = _labeled(app, "+")
            assert plus.region.y == seven.region.y
            assert plus.region.x > seven.region.x
            stage = app.query_one(".interactive-stage")
            assert plus.region.right <= stage.region.right
            assert stage.size.height >= 1
            display = app.query_one("#display", Static)
            assert display.region.width > 1
            assert "0" in str(display.render())
            show = app.query_one(".show-code")
            assert show.content_size.height >= 1
            assert str(show.label) == SHOW_CODE_LABEL

    asyncio.run(scenario())


def _labeled(app: App[None], label: str):
    from textual.widgets import Button

    for button in app.query(Button):
        if str(button.label) == label:
            return button
    raise AssertionError(label)
