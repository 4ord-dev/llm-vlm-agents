"""Validate a widget spec before anything is shown: schema, references, dry run."""

import json
import random
import re
from typing import Any

from pydantic import ValidationError

from agent_project.consts import (
    STATUS_OK,
    WIDGET_CELL_STYLES,
    WIDGET_COND_HINT,
    WIDGET_DRY_RUN_SEED,
    WIDGET_MAX_REPORTED_ERRORS,
    WIDGET_NO_KEYS_HINT,
    WIDGET_SMOKE_GAME_OVER,
    WIDGET_SMOKE_MIN_TICKS,
    WIDGET_SMOKE_TICKS,
)
from agent_project.widget_expr import FUNCTIONS, ExprError, check_expr
from agent_project.widget_help import (
    ACTION_MODELS,
    NODE_MODELS,
    allowed_fields,
    did_you_mean,
    example_for,
    load_example,
    model_for,
)
from agent_project.widget_normalise import loads_loose, normalise_spec
from agent_project.widget_runtime import WidgetError, WidgetRuntime, kind_of
from agent_project.widget_spec import (
    Action,
    ButtonNode,
    GameOverAction,
    GridNode,
    HeadingNode,
    IfAction,
    InputNode,
    ListNode,
    MessageAction,
    ProgressNode,
    SelectNode,
    SliderNode,
    StartTickAction,
    TextNode,
    ToggleNode,
    WidgetSpec,
    walk_nodes,
)

_TEMPLATE = re.compile(r"\{([^{}]+)\}")
_BIND_KINDS = {
    InputNode: "text",
    SliderNode: "number",
    ToggleNode: "bool",
    SelectNode: "text",
}
_GRID_NAMES = {"r", "c"}
_RESERVED = {"state", *FUNCTIONS}
_JSON_CONTEXT_CHARS = 40
_STATE_CHARS = 160


def validate_spec(raw: Any) -> tuple[WidgetSpec | None, list[str]]:
    """Return the parsed spec, or the precise errors the model must fix."""
    data = _as_dict(raw)
    if isinstance(data, str):
        return None, [data]
    data = normalise_spec(data)
    try:
        spec = WidgetSpec.model_validate(data)
    except ValidationError as error:
        return None, _schema_errors(error.errors(), data)
    errors = _reference_errors(spec)
    if not errors:
        errors = _dry_run_errors(spec)
    return (None, errors) if errors else (spec, [])


def normalisation_notes(raw: Any) -> list[str]:
    """What `normalise_spec` rewrote in a raw spec, for the model's result text."""
    data = _as_dict(raw)
    notes: list[str] = []
    if isinstance(data, dict):
        normalise_spec(data, notes)
    return notes


def _json_context(error: json.JSONDecodeError) -> str:
    """Where the JSON broke, with the characters around it."""
    start = max(error.pos - _JSON_CONTEXT_CHARS, 0)
    near = error.doc[start : error.pos + _JSON_CONTEXT_CHARS]
    return f"at character {error.pos}, near: {near}"


def _as_dict(raw: Any) -> dict[str, Any] | str:
    if isinstance(raw, str):
        try:
            raw = loads_loose(raw)
        except json.JSONDecodeError as error:
            return f"spec: not valid JSON ({error.msg}) {_json_context(error)}"
    if not isinstance(raw, dict):
        return "spec: must be an object with state and root"
    return raw


_STATE_VALUE_HELP = (
    "values must be numbers, text, true/false, or a list of those "
    "(a list of [r, c] pairs is allowed up to depth 2)"
)
_RANK_UNKNOWN, _RANK_MISSING, _RANK_TYPE, _RANK_LIMIT = range(4)
_DEPTHS = 100
_LIMIT_TYPES = {
    "too_long",
    "too_short",
    "greater_than",
    "greater_than_equal",
    "less_than",
    "less_than_equal",
    "value_error",
}


def _schema_errors(items: list[Any], data: Any) -> list[str]:
    """One short message per problem, unknown keys first, no union noise."""
    announced: set[str] = set()
    ranked = [_describe(item, data, announced) for item in items]
    ordered = sorted((entry for entry in ranked if entry), key=lambda e: e[0])
    return list(dict.fromkeys(text for _rank, text in ordered))


def _describe(item: Any, data: Any, announced: set[str]) -> tuple[int, str] | None:
    loc = tuple(item["loc"])
    kind = item["type"]
    if len(loc) >= 2 and loc[0] == "state":
        return _RANK_TYPE * _DEPTHS, f"state.{loc[1]}: {_STATE_VALUE_HELP}"
    if kind in ("extra_forbidden", "missing"):
        return _field_error(kind, loc, data, announced)
    if kind in ("union_tag_invalid", "union_tag_not_found"):
        return _RANK_MISSING * _DEPTHS + len(loc), _tag_error(item, loc, data)
    parts, _obj = _walk(loc, data)
    where = ".".join(parts)
    message = str(item["msg"]).removeprefix("Value error, ")
    rank = _RANK_LIMIT if kind in _LIMIT_TYPES else _RANK_TYPE
    return rank * _DEPTHS + len(parts), f"{where}: {message}" if where else message


def _field_error(
    kind: str, loc: tuple[Any, ...], data: Any, announced: set[str]
) -> tuple[int, str]:
    parts, parent = _walk(loc[:-1], data)
    field = str(loc[-1])
    where = ".".join(parts)
    model = model_for(tuple(parts), parent)
    first = where not in announced
    announced.add(where)
    help_text = ""
    if model is not None and first:
        example = example_for(model, parent)
        help_text = f" Allowed fields: {', '.join(allowed_fields(model))}."
        help_text += f" Example: {example}" if example else ""
    depth = len(parts)
    if kind == "missing":
        label = f"{where}.{field}" if where else field
        text = f"{label}: missing required field.{help_text}"
        return _RANK_MISSING * _DEPTHS + depth, text
    guess = did_you_mean(field, model) if model is not None else None
    hint = f" Did you mean '{guess}'?" if guess else ""
    label = where or "spec"
    node_kind = _kind_word(parent)
    if field == "cond" and isinstance(parent, dict) and parent.get("op") != "if":
        hint += f" {WIDGET_COND_HINT}"
    text = f"{label}{node_kind}: unknown field '{field}'.{hint}{help_text}"
    return _RANK_UNKNOWN * _DEPTHS + depth, text


def _kind_word(obj: Any) -> str:
    if not isinstance(obj, dict):
        return ""
    kind = obj.get("type") or obj.get("op")
    return f" ({kind})" if isinstance(kind, str) else ""


def _tag_error(item: Any, loc: tuple[Any, ...], data: Any) -> str:
    parts, _obj = _walk(loc, data)
    where = ".".join(parts) or "spec"
    discriminator = str(item.get("ctx", {}).get("discriminator", "'type'")).strip("'")
    names = list(ACTION_MODELS if discriminator == "op" else NODE_MODELS)
    got = item.get("ctx", {}).get("tag")
    seen = f" ('{got}' is not one)" if got else ""
    options = ", ".join(names)
    return f"{where}: needs a valid '{discriminator}'{seen}. Use one of: {options}"


def _walk(loc: tuple[Any, ...], data: Any) -> tuple[list[str], Any]:
    """Readable path parts and the JSON object at `loc`; union tags are skipped."""
    parts: list[str] = []
    current = data
    for position, element in enumerate(loc):
        if isinstance(element, int):
            parts[-1:] = [f"{parts[-1]}[{element}]"] if parts else [f"[{element}]"]
            current = current[element] if _has(current, element) else None
            continue
        if isinstance(current, dict) and element in current:
            parts.append(element)
            current = current[element]
            continue
        is_tag = isinstance(current, dict) and element in (
            current.get("type"),
            current.get("op"),
        )
        if is_tag or position < len(loc) - 1:
            continue
        parts.append(str(element))
        current = None
    return parts, current


def _has(container: Any, index: int) -> bool:
    return isinstance(container, list) and -len(container) <= index < len(container)


def _reference_errors(spec: WidgetSpec) -> list[str]:
    errors: list[str] = []
    names = set(spec.state)
    for key in spec.state:
        if key in _RESERVED:
            errors.append(f"state.{key}: this name is reserved, pick another")
    for path, node in walk_nodes(spec.root):
        errors.extend(_node_errors(spec, names, path, node))
    if spec.tick is not None:
        errors.extend(_expr_error(spec.tick.running, names, "tick.running"))
        errors.extend(_action_errors(spec.tick.actions, names, spec, "tick.actions"))
    for key, actions in spec.keys.items():
        errors.extend(_action_errors(actions, names, spec, f"keys.{key}"))
    return errors


def _node_errors(spec: WidgetSpec, names: set[str], path: str, node: Any) -> list[str]:
    errors: list[str] = []
    bind_kind = _BIND_KINDS.get(type(node))
    if bind_kind is not None:
        errors.extend(_bind_errors(spec, path, node, bind_kind))
    scope = names | _GRID_NAMES if isinstance(node, GridNode) else names
    if isinstance(node, ListNode):
        errors.extend(_expr_error(node.items, names, f"{path}.items"))
    if isinstance(node, ProgressNode):
        errors.extend(_expr_error(node.value, names, f"{path}.value"))
    if isinstance(node, GridNode) and node.cell_style:
        errors.extend(_expr_error(node.cell_style, scope, f"{path}.cell_style"))
    for field, text in _templates(node):
        errors.extend(_template_errors(text, scope, f"{path}.{field}"))
    for field, actions in _action_fields(node):
        errors.extend(_action_errors(actions, scope, spec, f"{path}.{field}"))
    return errors


def _bind_errors(spec: WidgetSpec, path: str, node: Any, kind: str) -> list[str]:
    where = f"{path}.bind"
    if node.bind not in spec.state:
        return [f"{where}: unknown state key {node.bind}"]
    actual = kind_of(spec.state[node.bind])
    if actual != kind:
        return [f"{where}: {node.bind} is {actual}, this node needs {kind}"]
    if isinstance(node, SelectNode) and spec.state[node.bind] not in node.options:
        return [f"{where}: initial value of {node.bind} is not in options"]
    return []


def _templates(node: Any) -> list[tuple[str, str]]:
    if isinstance(node, HeadingNode | TextNode):
        return [("text", node.text)]
    if isinstance(node, GridNode):
        return [("cell" if node.cell else "label", node.template)]
    if isinstance(node, ButtonNode):
        return [("label", node.label)]
    if isinstance(node, ToggleNode):
        return [("label", node.label)]
    return []


def _action_fields(node: Any) -> list[tuple[str, list[Action]]]:
    if isinstance(node, ButtonNode | GridNode):
        return [("on_click", node.on_click)]
    if isinstance(node, InputNode):
        return [("on_submit", node.on_submit)]
    return []


def _expr_error(expression: str, names: set[str], where: str) -> list[str]:
    try:
        check_expr(expression, names)
    except ExprError as error:
        return [f"{where}: {error}"]
    return []


def _template_errors(text: str, names: set[str], where: str) -> list[str]:
    errors: list[str] = []
    for found in _TEMPLATE.findall(text):
        errors.extend(_expr_error(found, names, where))
    return errors


def _action_errors(
    actions: list[Action], names: set[str], spec: WidgetSpec, base: str
) -> list[str]:
    errors: list[str] = []
    for index, action in enumerate(actions):
        where = f"{base}[{index}]"
        if isinstance(action, IfAction):
            errors.extend(_expr_error(action.cond, names, f"{where}.cond"))
            errors.extend(_action_errors(action.then, names, spec, f"{where}.then"))
            errors.extend(_action_errors(action.else_, names, spec, f"{where}.else"))
            continue
        if isinstance(action, MessageAction | GameOverAction):
            errors.extend(_template_errors(action.text, names, f"{where}.text"))
            continue
        key = getattr(action, "key", None)
        if key is not None and key not in spec.state:
            errors.append(f"{where}.key: unknown state key {key}")
        expr = getattr(action, "expr", None)
        if expr is not None:
            errors.extend(_expr_error(expr, names, f"{where}.expr"))
    return errors


def _dry_run_errors(spec: WidgetSpec) -> list[str]:
    """Fire every event once on a fresh runtime and render every template."""
    errors: list[str] = []
    for path, node in walk_nodes(spec.root):
        for event, value in _events(node):
            runtime = WidgetRuntime(spec, random.Random(WIDGET_DRY_RUN_SEED))
            try:
                runtime.dispatch(path, event, value)
                _render_node(runtime, path, node)
            except WidgetError as error:
                errors.append(str(error))
        runtime = WidgetRuntime(spec, random.Random(WIDGET_DRY_RUN_SEED))
        try:
            _render_node(runtime, path, node)
        except WidgetError as error:
            errors.append(str(error))
    errors.extend(_timed_errors(spec))
    if not errors:
        errors.extend(_smoke_play_errors(spec))
    return list(dict.fromkeys(errors))


def _has_start(actions: list[Action]) -> bool:
    for action in actions:
        if isinstance(action, StartTickAction):
            return True
        if isinstance(action, IfAction) and (
            _has_start(action.then) or _has_start(action.else_)
        ):
            return True
    return False


def _start_buttons(spec: WidgetSpec) -> list[str]:
    return [
        path
        for path, node in walk_nodes(spec.root)
        if isinstance(node, ButtonNode) and _has_start(node.on_click)
    ]


def _owner_controls(spec: WidgetSpec) -> bool:
    """Whether anything but Start lets the owner act on the widget."""
    starts = set(_start_buttons(spec))
    for path, node in walk_nodes(spec.root):
        if path in starts:
            continue
        if isinstance(node, ButtonNode | InputNode | SliderNode | ToggleNode):
            return True
        if isinstance(node, SelectNode):
            return True
        if isinstance(node, GridNode) and node.on_click:
            return True
    return False


def _brief_state(runtime: WidgetRuntime) -> str:
    return json.dumps(runtime.state, default=str)[:_STATE_CHARS]


def _smoke_play_errors(spec: WidgetSpec) -> list[str]:
    """Press Start, run a few ticks, and refuse a game that ends at once."""
    if spec.tick is None:
        return []
    errors: list[str] = []
    for path in _start_buttons(spec):
        runtime = WidgetRuntime(spec, random.Random(WIDGET_DRY_RUN_SEED))
        try:
            runtime.dispatch(path, "click")
            for number in range(1, WIDGET_SMOKE_TICKS + 1):
                runtime.tick()
                if runtime.ticking:
                    continue
                if number < WIDGET_SMOKE_MIN_TICKS:
                    state = _brief_state(runtime)
                    errors.append(
                        WIDGET_SMOKE_GAME_OVER.format(tick=number, state=state)
                    )
                break
        except WidgetError as error:
            errors.append(str(error))
    errors.extend(_steering_errors(spec))
    return errors


def _steering_errors(spec: WidgetSpec) -> list[str]:
    """A ticking widget that moves but cannot be steered is not playable."""
    if spec.keys or _owner_controls(spec):
        return []
    runtime = WidgetRuntime(spec, random.Random(WIDGET_DRY_RUN_SEED))
    before = json.dumps(runtime.state, default=str)
    try:
        for _ in range(WIDGET_SMOKE_MIN_TICKS):
            runtime.tick(force=True)
    except WidgetError:
        return []
    moved = json.dumps(runtime.state, default=str) != before
    return [WIDGET_NO_KEYS_HINT] if moved else []


def _timed_errors(spec: WidgetSpec) -> list[str]:
    """Run the tick and every key binding once on a fresh runtime."""
    errors: list[str] = []
    steps = [lambda rt: rt.tick(force=True)]
    steps.extend(lambda rt, key=key: rt.press(key) for key in spec.keys)
    for step in steps:
        runtime = WidgetRuntime(spec, random.Random(WIDGET_DRY_RUN_SEED))
        try:
            step(runtime)
        except WidgetError as error:
            errors.append(str(error))
    return errors


def _events(node: Any) -> list[tuple[str, Any]]:
    if isinstance(node, ButtonNode):
        return [("click", None)]
    if isinstance(node, GridNode):
        return [("click", (0, 0)), ("click", (node.rows - 1, node.cols - 1))]
    if isinstance(node, InputNode):
        return [("submit", "test")]
    if isinstance(node, SliderNode):
        return [("change", node.min), ("change", node.max)]
    if isinstance(node, ToggleNode):
        return [("change", True), ("change", False)]
    if isinstance(node, SelectNode):
        return [("change", option) for option in node.options]
    return []


def _render_node(runtime: WidgetRuntime, path: str, node: Any) -> None:
    try:
        for _field, text in _templates(node):
            extra = {"r": 0, "c": 0} if isinstance(node, GridNode) else None
            runtime.render(text, extra)
        if isinstance(node, GridNode) and node.cell_style:
            _check_cell_style(runtime, node, path)
        if isinstance(node, ListNode):
            if kind_of(runtime.value_of(node.items)) != "list":
                raise WidgetError("items must evaluate to a list", f"{path}.items")
        if isinstance(node, ProgressNode):
            if kind_of(runtime.value_of(node.value)) != "number":
                raise WidgetError("value must evaluate to a number", f"{path}.value")
    except ExprError as error:
        raise WidgetError(str(error), path) from error
    except WidgetError as error:
        if error.location:
            raise
        raise WidgetError(error.message, path) from error


def _check_cell_style(runtime: WidgetRuntime, node: GridNode, path: str) -> None:
    corners = ((0, 0), (node.rows - 1, node.cols - 1))
    for row, col in corners:
        style = runtime.value_of(node.cell_style or "", {"r": row, "c": col})
        if style not in WIDGET_CELL_STYLES:
            allowed = ", ".join(WIDGET_CELL_STYLES)
            raise WidgetError(
                f"cell_style must return one of: {allowed}.", f"{path}.cell_style"
            )


def format_errors(errors: list[str]) -> str:
    """Message the model reads. Short, with the exact locations."""
    shown = errors[:WIDGET_MAX_REPORTED_ERRORS]
    extra = len(errors) - len(shown)
    lines = [f"- {item}" for item in shown]
    if extra > 0:
        lines.append(f"- and {extra} more")
    return "Fix these problems and call show_widget again:\n" + "\n".join(lines)


def widget_request(arguments: Any, observation: str) -> tuple[str, dict] | None:
    """(title, spec) for the UI, only when Python accepted the spec."""
    try:
        result = json.loads(observation)
    except json.JSONDecodeError:
        return None
    if not isinstance(result, dict) or result.get("status") != STATUS_OK:
        return None
    raw = arguments
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except json.JSONDecodeError:
            return None
    if not isinstance(raw, dict):
        return None
    spec = _as_dict(raw.get("spec") or load_example(str(raw.get("example") or "")))
    if isinstance(spec, str):
        return None
    title = str(raw.get("title") or spec.get("title") or "Widget")
    return title, {**spec, "title": title}
