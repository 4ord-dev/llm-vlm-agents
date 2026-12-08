"""What the model needs to write a valid widget spec: fields, examples, templates.

The same tables feed the error messages, the `widget_help` tool, and the tests that
keep every example honest.
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import BaseModel

from agent_project.consts import (
    WIDGET_CELL_STYLES,
    WIDGET_COND_HINT,
    WIDGET_EXAMPLES_DIR,
    WIDGET_HELP_FULL_NOTE,
    WIDGET_HELP_TOPICS,
    WIDGET_KEY_NAMES,
)
from agent_project.widget_expr import FUNCTIONS
from agent_project.widget_spec import (
    AddAction,
    AppendAction,
    ButtonNode,
    ClearAction,
    ColumnNode,
    DividerNode,
    GameOverAction,
    GridNode,
    HeadingNode,
    IfAction,
    InputNode,
    InsertAction,
    ListNode,
    MessageAction,
    PopAction,
    ProgressNode,
    RandomIntAction,
    RemoveAction,
    RowNode,
    SelectNode,
    SetAction,
    SliderNode,
    StartTickAction,
    StopTickAction,
    TextNode,
    TickSpec,
    ToggleAction,
    ToggleNode,
    WidgetSpec,
)

REPO_ROOT = Path(__file__).resolve().parents[2]
TICK_TOPIC = "tick"

NODE_MODELS: dict[str, type[BaseModel]] = {
    "column": ColumnNode,
    "row": RowNode,
    "heading": HeadingNode,
    "text": TextNode,
    "button": ButtonNode,
    "input": InputNode,
    "slider": SliderNode,
    "toggle": ToggleNode,
    "select": SelectNode,
    "list": ListNode,
    "grid": GridNode,
    "canvas": GridNode,
    "progress": ProgressNode,
    "divider": DividerNode,
}
ACTION_MODELS: dict[str, type[BaseModel]] = {
    "set": SetAction,
    "add": AddAction,
    "toggle": ToggleAction,
    "random_int": RandomIntAction,
    "append": AppendAction,
    "clear": ClearAction,
    "pop": PopAction,
    "insert": InsertAction,
    "remove": RemoveAction,
    "start_tick": StartTickAction,
    "stop_tick": StopTickAction,
    "game_over": GameOverAction,
    "message": MessageAction,
    "if": IfAction,
}
NODE_EXAMPLES = {
    "column": '{"type": "column", "children": [{"type": "text", "text": "Hi"}]}',
    "row": '{"type": "row", "children": [{"type": "button", "label": "A"}]}',
    "heading": '{"type": "heading", "text": "Score: {score}"}',
    "text": '{"type": "text", "text": "Score: {score}"}',
    "button": (
        '{"type": "button", "label": "+1", '
        '"on_click": [{"op": "add", "key": "n", "expr": "1"}]}'
    ),
    "input": '{"type": "input", "bind": "name", "placeholder": "Type here"}',
    "slider": '{"type": "slider", "bind": "tip", "min": 0, "max": 30, "step": 1}',
    "toggle": '{"type": "toggle", "bind": "on", "label": "Enabled"}',
    "select": '{"type": "select", "bind": "unit", "options": ["km", "mi"]}',
    "list": '{"type": "list", "items": "todos"}',
    "grid": (
        '{"type": "grid", "rows": 3, "cols": 3, "cell": "{r * 3 + c}", '
        '"on_click": [{"op": "set", "key": "pick", "expr": "r * 3 + c"}]}'
    ),
    "canvas": (
        '{"type": "canvas", "rows": 10, "cols": 10, "cell": "", '
        "\"cell_style\": \"'snake' if contains(body, [r, c]) else 'empty'\"}"
    ),
    "progress": '{"type": "progress", "value": "score", "max": 10}',
    "divider": '{"type": "divider"}',
}
ACTION_EXAMPLES = {
    "set": '{"op": "set", "key": "hint", "expr": "\'Higher\'"}',
    "add": '{"op": "add", "key": "score", "expr": "1"}',
    "toggle": '{"op": "toggle", "key": "on"}',
    "random_int": '{"op": "random_int", "key": "secret", "lo": 1, "hi": 10}',
    "append": '{"op": "append", "key": "todos", "expr": "item"}',
    "clear": '{"op": "clear", "key": "todos"}',
    "pop": '{"op": "pop", "key": "snake", "index": -1}',
    "insert": '{"op": "insert", "key": "snake", "index": 0, "expr": "[nr, nc]"}',
    "remove": '{"op": "remove", "key": "todos", "expr": "item"}',
    "start_tick": '{"op": "start_tick"}',
    "stop_tick": '{"op": "stop_tick"}',
    "game_over": '{"op": "game_over", "text": "Game over. Score: {score}"}',
    "message": '{"op": "message", "text": "Saved"}',
    "if": (
        '{"op": "if", "cond": "score > 3", "then": [{"op": "message", '
        '"text": "Nice"}], "else": []}'
    ),
}
SPEC_EXAMPLE = (
    '{"state": {"n": 0}, "root": {"type": "column", "children": [{"type": "text", '
    '"text": "{n}"}, {"type": "button", "label": "+1", "on_click": '
    '[{"op": "add", "key": "n", "expr": "1"}]}]}}'
)
TICK_EXAMPLE = (
    '{"interval_ms": 200, "running": "playing", '
    '"actions": [{"op": "add", "key": "n", "expr": "1"}]}'
)
KEYS_EXAMPLE = (
    '{"ArrowUp": [{"op": "set", "key": "dir_r", "expr": "-1"}], '
    '"Space": [{"op": "toggle", "key": "playing"}]}'
)
_TEXT_FIELDS = ("text", "cell", "label")
SYNONYMS: dict[str, tuple[str, ...]] = {
    "content": _TEXT_FIELDS,
    "title": ("text",),
    "caption": ("label", "text"),
    "text": ("label",),
    "cells": ("cell",),
    "celltemplate": ("cell",),
    "onclick": ("on_click",),
    "onpress": ("on_click",),
    "onsubmit": ("on_submit",),
    "onkey": ("keys",),
    "onkeydown": ("keys",),
    "onkeypress": ("keys",),
    "keyboard": ("keys",),
    "keybindings": ("keys",),
    "timer": ("tick",),
    "interval": ("tick",),
    "loop": ("tick",),
    "onchange": ("bind",),
    "value": ("bind", "expr"),
    "action": ("on_click", "op"),
    "actions": ("on_click",),
    "color": ("cell_style",),
    "style": ("cell_style",),
    "width": ("cols",),
    "height": ("rows",),
}
REFERENCE = f"""A widget is JSON: {{"state": {{name: value}}, "root": node, optional
"tick", optional "keys"}}. State values: number, text, true/false, or a list of
those (a list of [r, c] pairs is allowed, depth 2, at most 400 values).
Nodes ("type"): {", ".join(NODE_MODELS)}. Actions ("op"): {", ".join(ACTION_MODELS)}.
Button text is "label"; text and heading use "text"; a grid cell uses "cell".
{{expr}} inside text shows a value. Expressions: state names, + - * / // % **,
comparisons, and, or, not, true, false, x if c else y, list[i], list[a:b], [a, b],
and the functions {", ".join(FUNCTIONS)}. In a grid, r and c are the row and column;
"cell_style" returns one of {", ".join(WIDGET_CELL_STYLES)}.
"tick": {TICK_EXAMPLE}
"keys" (names: arrows, Space, Enter, Escape, a-z, 0-9): {KEYS_EXAMPLE}
Minimal widget: {SPEC_EXAMPLE}
Topics for widget_help: {", ".join(WIDGET_HELP_TOPICS)}, tick."""


def model_for(path: tuple[object, ...], obj: object) -> type[BaseModel] | None:
    """The Pydantic model that describes the JSON object at `path`."""
    if not path:
        return WidgetSpec
    if path[-1] == "tick":
        return TickSpec
    if not isinstance(obj, dict):
        return None
    op = obj.get("op")
    if isinstance(op, str) and op in ACTION_MODELS:
        return ACTION_MODELS[op]
    kind = obj.get("type")
    if isinstance(kind, str) and kind in NODE_MODELS:
        return NODE_MODELS[kind]
    return None


def allowed_fields(model: type[BaseModel]) -> list[str]:
    """Field names (aliases when set) a JSON object of this model may carry."""
    return [item.alias or name for name, item in model.model_fields.items()]


def example_for(model: type[BaseModel], obj: object) -> str:
    """One line of valid JSON for this model."""
    if model is WidgetSpec:
        return SPEC_EXAMPLE
    if model is TickSpec:
        return TICK_EXAMPLE
    if isinstance(obj, dict):
        key = obj.get("op") if obj.get("op") in ACTION_EXAMPLES else obj.get("type")
        table = ACTION_EXAMPLES if "op" in obj else NODE_EXAMPLES
        return table.get(str(key), "")
    return ""


def did_you_mean(key: str, model: type[BaseModel]) -> str | None:
    """A field of `model` the model probably meant, from the synonym table."""
    normal = key.replace("_", "").replace("-", "").lower()
    allowed = allowed_fields(model)
    for candidate in SYNONYMS.get(normal, ()):
        if candidate in allowed:
            return candidate
    for name in allowed:
        if name.replace("_", "") == normal:
            return name
    return None


def example_names() -> list[str]:
    """Catalog templates that exist on disk, in topic order."""
    return [name for name in WIDGET_HELP_TOPICS if example_path(name).is_file()]


def example_path(name: str) -> Path:
    return REPO_ROOT / WIDGET_EXAMPLES_DIR / f"{name}.json"


def load_example(name: str) -> dict | None:
    """The catalog spec for a template name, or None when it is not there."""
    if not name.isidentifier():
        return None
    path = example_path(name)
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


_TEMPLATE_RULES = (
    ("snake", ("snake", "tick", "arrowup")),
    ("tic_tac_toe", ("tic", "tac", "noughts", "board")),
    ("guess", ("guess", "secret", "higher")),
    ("timer", ("timer", "stopwatch", "seconds", "countdown")),
    ("form", ("form", "calculator", "tip", "bill", "convert")),
)


def catalog_match(spec: object, title: str = "") -> str | None:
    """The catalog name whose words appear in a spec or title, or None."""
    text = (json.dumps(spec, default=str) if spec else "") + f" {title}"
    text = text.lower()
    best: tuple[str | None, int] = (None, 0)
    for name, words in _TEMPLATE_RULES:
        score = sum(word in text for word in words)
        if score > best[1]:
            best = (name, score)
    return best[0]


def closest_template(spec: object) -> str:
    """The catalog name closest to a spec: by words in its title, state, and nodes."""
    return catalog_match(spec) or "counter"


def retry_hint(arguments: object) -> str:
    """The catalog template closest to a failed spec, for the retry."""
    raw = arguments
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except ValueError:
            raw = {}
    spec = raw.get("spec") if isinstance(raw, dict) else None
    return help_text(closest_template(spec))


def _outline(example: dict) -> str:
    """A few words about what a catalog example contains, not the JSON itself."""
    parts = [f"state: {', '.join(example.get('state', {}))}"]
    kinds = sorted({node.get("type", "") for _p, node in _nodes(example.get("root"))})
    parts.append(f"nodes: {', '.join(kind for kind in kinds if kind)}")
    tick = example.get("tick")
    if isinstance(tick, dict):
        parts.append(f"tick every {tick.get('interval_ms')} ms")
    keys = example.get("keys")
    if keys:
        parts.append(f"keys: {', '.join(keys)}")
    return "; ".join(parts)


def _nodes(node: object, path: str = "root"):
    if not isinstance(node, dict):
        return
    yield path, node
    for index, child in enumerate(node.get("children", [])):
        yield from _nodes(child, f"{path}.children[{index}]")


def _first_branch(actions: object) -> dict | None:
    """The first `if` with both branches in an action list, searched depth-first."""
    for action in actions if isinstance(actions, list) else []:
        if not isinstance(action, dict):
            continue
        if action.get("op") == "if" and action.get("else"):
            return action
        for field in ("then", "else"):
            found = _first_branch(action.get(field))
            if found is not None:
                return found
    return None


def _tick_help() -> str:
    """How `tick` works, with one real `if` taken from the snake example."""
    snake = load_example("snake") or {}
    tick = snake.get("tick")
    branch = _first_branch(tick.get("actions") if isinstance(tick, dict) else None)
    lines = [f'"tick": {TICK_EXAMPLE}', WIDGET_COND_HINT]
    if branch is not None:
        lines.append("Branching example: " + json.dumps(branch, separators=(",", ":")))
    return "\n".join(lines)


def help_text(topic: str, full: bool = False) -> str:
    """The reference; for a catalog topic the ready-to-use line, or the full JSON."""
    if topic == "reference":
        return REFERENCE
    if topic == TICK_TOPIC:
        return _tick_help()
    example = load_example(topic)
    if example is None:
        return f"{REFERENCE}\nNo example named {topic}."
    ready = f'Ready: call show_widget(example="{topic}", title=...). Never retype it.'
    if not full:
        return f"{ready}\nOutline ({_outline(example)}).\n{WIDGET_HELP_FULL_NOTE}"
    return f"{ready}\nExample '{topic}' (valid, ready to pass as spec):\n" + json.dumps(
        example, separators=(",", ":")
    )


__all__ = [
    "ACTION_EXAMPLES",
    "KEYS_EXAMPLE",
    "NODE_EXAMPLES",
    "REFERENCE",
    "TICK_EXAMPLE",
    "WIDGET_KEY_NAMES",
    "allowed_fields",
    "closest_template",
    "did_you_mean",
    "example_for",
    "example_names",
    "help_text",
    "load_example",
    "model_for",
]
