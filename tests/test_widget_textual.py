"""The TUI renders the same specs with Textual controls."""

import asyncio

from textual.app import App, ComposeResult
from textual.widgets import Button, Input, Static
from widget_fixtures import GUESS_SPEC

from agent_project.widget_spec_textual import SpecWidget


class _Host(App[None]):
    def __init__(self, spec: dict) -> None:
        super().__init__()
        self._spec = spec

    def compose(self) -> ComposeResult:
        yield SpecWidget("Guess", self._spec)


def test_input_submit_and_button_work():
    app = _Host(GUESS_SPEC)

    async def scenario() -> None:
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            widget = app.query_one(SpecWidget)
            field = app.query_one(Input)
            field.value = "3"
            await pilot.pause()
            await field.action_submit()
            await pilot.pause()
            assert widget.runtime.state["hint"] == "Higher"
            new_game = next(b for b in app.query(Button) if str(b.label) == "New game")
            await pilot.click(f"#{new_game.id}")
            await pilot.pause()
            assert 1 <= widget.runtime.state["secret"] <= 10

    asyncio.run(scenario())


def test_invalid_spec_shows_one_error_line():
    app = _Host({"state": {}, "root": {"type": "text", "text": "{x}"}})

    async def scenario() -> None:
        async with app.run_test(size=(80, 30)) as pilot:
            await pilot.pause()
            errors = list(app.query(".spec-error").results(Static))
            assert len(errors) == 1

    asyncio.run(scenario())


def test_snake_runs_in_the_tui_with_keys_and_a_timer():
    from agent_project.widget_help import load_example

    app = _Host(load_example("snake"))

    async def scenario() -> None:
        async with app.run_test(size=(80, 40)) as pilot:
            await pilot.pause()
            widget = app.query_one(SpecWidget)
            start = next(
                b for b in app.query(Button) if str(b.label) == "Start / Restart"
            )
            await pilot.click(f"#{start.id}")
            await pilot.pause()
            head = list(widget.runtime.state["snake"][0])
            widget.focus()
            await pilot.press("down")
            widget._on_tick()
            await pilot.pause()
            assert widget.runtime.state["snake"][0][0] > head[0]
            assert widget.runtime.state["dir_r"] == 1

    asyncio.run(scenario())
