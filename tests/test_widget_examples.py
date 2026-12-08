"""The widget catalog is valid, dry-runs, and plays: snake, tic-tac-toe, timer."""

import json
import random
from pathlib import Path

import pytest
from widget_fixtures import NAIVE_SNAKE_SPEC

from agent_project.consts import (
    STATUS_INVALID,
    STATUS_OK,
    TOOL_SHOW_WIDGET,
    TOOL_WIDGET_HELP,
    WIDGET_HELP_TOPICS,
)
from agent_project.widget_check import format_errors, validate_spec
from agent_project.widget_help import (
    ACTION_EXAMPLES,
    ACTION_MODELS,
    NODE_EXAMPLES,
    NODE_MODELS,
    REPO_ROOT,
    closest_template,
    example_names,
    load_example,
)
from agent_project.widget_runtime import WidgetRuntime

CATALOG = REPO_ROOT / "eval" / "widget_examples"
TEMPLATES = [name for name in WIDGET_HELP_TOPICS if name != "reference"]


def _runtime(name: str, seed: int = 1) -> WidgetRuntime:
    spec, errors = validate_spec(load_example(name))
    assert errors == []
    return WidgetRuntime(spec, random.Random(seed))


@pytest.mark.parametrize("name", TEMPLATES)
def test_every_example_validates_and_dry_runs(name: str) -> None:
    spec, errors = validate_spec(load_example(name))
    assert errors == []
    assert spec is not None


def test_catalog_has_exactly_the_help_topics() -> None:
    on_disk = {path.stem for path in CATALOG.glob("*.json")}
    assert on_disk == set(TEMPLATES)
    assert example_names() == TEMPLATES


def test_every_one_line_example_is_valid_json_for_its_model() -> None:
    for kind, text in NODE_EXAMPLES.items():
        data = json.loads(text)
        assert data["type"] == kind
        NODE_MODELS[kind].model_validate(data)
    for op, text in ACTION_EXAMPLES.items():
        data = json.loads(text)
        assert data["op"] == op
        ACTION_MODELS[op].model_validate(data)
    assert set(NODE_EXAMPLES) == set(NODE_MODELS)
    assert set(ACTION_EXAMPLES) == set(ACTION_MODELS)


def test_counter_and_timer_play() -> None:
    counter = _runtime("counter")
    buttons = {
        node.label: path
        for path, node in counter.nodes.items()
        if node.type == "button"
    }
    counter.dispatch(buttons["+1"], "click")
    counter.dispatch(buttons["+1"], "click")
    counter.dispatch(buttons["-1"], "click")
    assert counter.state["count"] == 1
    timer = _runtime("timer")
    assert timer.tick() == [] and timer.state["seconds"] == 0
    timer.state["on"] = True
    timer.tick()
    timer.tick()
    assert timer.state["seconds"] == 2


def _start_snake(seed: int = 1) -> WidgetRuntime:
    runtime = _runtime("snake", seed)
    start = next(path for path, node in runtime.nodes.items() if node.type == "button")
    runtime.dispatch(start, "click")
    return runtime


def test_snake_moves_turns_eats_and_dies() -> None:
    runtime = _start_snake()
    head = runtime.state["snake"][0]
    for _ in range(3):
        runtime.tick()
    assert runtime.state["snake"][0] == [head[0], head[1] + 3]
    assert len(runtime.state["snake"]) == 3
    runtime.press("ArrowDown")
    runtime.tick()
    assert runtime.state["snake"][0] == [head[0] + 1, head[1] + 3]
    runtime.press("ArrowUp")  # reversing is ignored
    assert runtime.state["dir_r"] == 1
    runtime.state["fr"], runtime.state["fc"] = (
        runtime.state["snake"][0][0] + 1,
        runtime.state["snake"][0][1],
    )
    runtime.tick()
    assert runtime.state["score"] == 1
    assert len(runtime.state["snake"]) == 4


def test_snake_runs_ten_ticks_with_key_turns() -> None:
    runtime = _start_snake()
    for index in range(10):
        if index == 4:
            runtime.press("ArrowDown")
        if index == 7:
            runtime.press("ArrowLeft")
        runtime.tick()
    assert runtime.ticking
    assert len(runtime.state["snake"]) == 3


def test_snake_self_collision_ends_the_game() -> None:
    runtime = _start_snake()
    runtime.state["snake"] = [[5, 5], [5, 6], [6, 6], [6, 5], [6, 4]]
    runtime.state["dir_r"], runtime.state["dir_c"] = 1, 0
    messages = runtime.tick()
    assert messages == ["Game over. Score: 0"]
    assert runtime.ticking is False
    assert runtime.tick() == []


def test_snake_wall_ends_the_game() -> None:
    runtime = _start_snake()
    runtime.state["snake"] = [[0, 5], [1, 5], [2, 5]]
    runtime.state["dir_r"], runtime.state["dir_c"] = -1, 0
    assert runtime.tick()[0].startswith("Game over")


def test_snake_waits_for_start() -> None:
    runtime = _runtime("snake")
    before = [list(cell) for cell in runtime.state["snake"]]
    runtime.tick()
    assert runtime.state["snake"] == before


def test_tic_tac_toe_x_wins_the_top_row() -> None:
    runtime = _runtime("tic_tac_toe")
    grid = next(path for path, node in runtime.nodes.items() if node.type == "grid")
    for row, col in [(0, 0), (1, 0), (0, 1), (1, 1), (0, 2)]:
        runtime.dispatch(grid, "click", (row, col))
    assert runtime.state["status"] == "X wins!"
    runtime.dispatch(grid, "click", (2, 2))
    assert runtime.state["board"][8] == ""


def test_tic_tac_toe_ignores_taken_cells() -> None:
    runtime = _runtime("tic_tac_toe")
    grid = next(path for path, node in runtime.nodes.items() if node.type == "grid")
    runtime.dispatch(grid, "click", (1, 1))
    runtime.dispatch(grid, "click", (1, 1))
    assert runtime.state["board"].count("X") == 1
    assert runtime.state["turn"] == "O"


def test_naive_snake_feedback_names_the_real_fields() -> None:
    spec, errors = validate_spec(NAIVE_SNAKE_SPEC)
    assert spec is None
    first_six = "\n".join(format_errors(errors).splitlines()[:6])
    for word in ("tick", "keys", "text", "on_click"):
        assert word in first_six
    assert "state.snake.int" not in format_errors(errors)
    assert len(errors) <= 8 or "more" in format_errors(errors)


def test_state_noise_collapses_to_one_line_per_key() -> None:
    bad = {"state": {"snake": {"a": 1}}, "root": {"type": "text", "text": "x"}}
    _spec, errors = validate_spec(bad)
    assert len(errors) == 1
    assert errors[0].startswith("state.snake: values must be numbers")


def test_unknown_node_type_lists_the_valid_ones() -> None:
    bad = {"root": {"type": "canvas2", "rows": 1}}
    _spec, errors = validate_spec(bad)
    assert "Use one of: column, row" in errors[0]


def test_closest_template_follows_the_words() -> None:
    assert closest_template({"title": "Snake game", "tick": {}}) == "snake"
    assert closest_template({"title": "Tic tac toe"}) == "tic_tac_toe"
    assert closest_template(None) == "counter"


def test_widget_help_tool_returns_reference_and_examples(store) -> None:
    from agent_project.tools import execute_tool

    reference = execute_tool(store, TOOL_WIDGET_HELP, {})
    assert reference.status == STATUS_OK
    assert "tick" in reference.text and "keys" in reference.text
    snake = execute_tool(store, TOOL_WIDGET_HELP, {"topic": "snake", "full": True})
    assert snake.status == STATUS_OK
    assert "cell_style" in snake.text
    bad = execute_tool(store, TOOL_WIDGET_HELP, {"topic": "nope"})
    assert "Tool error" in bad.text or bad.status == STATUS_INVALID


def test_second_invalid_show_widget_points_at_the_catalog_example(store) -> None:
    from agent_project.agent import run_agent
    from agent_project.llm import MockClient

    def call(index: int) -> dict:
        arguments = json.dumps(
            {"title": "Snake", "spec": {**NAIVE_SNAKE_SPEC, "title": f"s{index}"}}
        )
        return {
            "text": "",
            "tool_calls": [
                {"id": f"c{index}", "name": TOOL_SHOW_WIDGET, "arguments": arguments}
            ],
        }

    seen: list[str] = []

    class Recording(MockClient):
        def complete(self, messages, tools=None, **kwargs):
            seen.append(json.dumps(messages))
            return super().complete(messages, tools, **kwargs)

    client = Recording([call(1), call(2), {"text": "done", "tool_calls": []}])
    run_agent("Make a snake game", client, store)
    first_followup, second_followup = seen[1], seen[2]
    assert 'show_widget(example=\\"snake\\"' not in first_followup
    assert 'show_widget(example=\\"snake\\"' in second_followup


def test_example_files_are_small_enough_to_show_a_model() -> None:
    for path in Path(CATALOG).glob("*.json"):
        assert path.stat().st_size < 4000


def test_show_widget_accepts_an_example_name(store) -> None:
    from agent_project.tools import execute_tool
    from agent_project.widget_check import widget_request

    arguments = {"example": "snake", "title": "Snake"}
    result = execute_tool(store, "show_widget", arguments)
    assert '"ok"' in result.text
    request = widget_request(arguments, result.text)
    assert request is not None
    assert request[1]["tick"]


def test_show_widget_needs_spec_or_known_example(store) -> None:
    from agent_project.tools import execute_tool

    assert "invalid" in execute_tool(store, "show_widget", {"title": "x"}).text
    escape = {"example": "../../pyproject"}
    assert "invalid" in execute_tool(store, "show_widget", escape).text
