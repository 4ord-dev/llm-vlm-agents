"""Validate a widget spec before anything is shown: schema, references, dry run."""

import json
import random
import re
from typing import Any

from pydantic import ValidationError

from agent_project.consts import (
    STATUS_OK,
    WIDGET_DRY_RUN_SEED,
    WIDGET_MAX_REPORTED_ERRORS,
)
from agent_project.widget_expr import FUNCTIONS, ExprError, check_expr
from agent_project.widget_runtime import WidgetError, WidgetRuntime, kind_of
from agent_project.widget_spec import (
    Action,
    ButtonNode,
    GridNode,
    HeadingNode,
    IfAction,
    InputNode,
    ListNode,
    MessageAction,
    ProgressNode,
    SelectNode,
    SliderNode,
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


def validate_spec(raw: Any) -> tuple[WidgetSpec | None, list[str]]:
    """Return the parsed spec, or the precise errors the model must fix."""
    data = _as_dict(raw)
    if isinstance(data, str):
        return None, [data]
    try:
        spec = WidgetSpec.model_validate(data)
    except ValidationError as error:
        return None, [_schema_error(item, data) for item in error.errors()]
    errors = _reference_errors(spec)
    if not errors:
        errors = _dry_run_errors(spec)
    return (None, errors) if errors else (spec, [])


def _as_dict(raw: Any) -> dict[str, Any] | str:
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as error:
            return f"spec: not valid JSON ({error.msg})"
    if not isinstance(raw, dict):
        return "spec: must be an object with state and root"
    return raw


def _schema_error(item: Any, data: Any) -> str:
    location = _location(item["loc"], data)
    message = str(item["msg"]).removeprefix("Value error, ")
    return f"{location}: {message}" if location else message


def _location(loc: tuple[Any, ...], data: Any) -> str:
    """Drop union tags Pydantic adds, so the path matches the model's JSON."""
    parts: list[str] = []
    current = data
    for position, element in enumerate(loc):
        last = position == len(loc) - 1
        if isinstance(element, int):
            parts[-1:] = [f"{parts[-1]}[{element}]"] if parts else [f"[{element}]"]
            current = current[element] if _has(current, element) else None
            continue
        if not last and isinstance(current, dict) and element not in current:
            if element in (current.get("type"), current.get("op")):
                continue
        parts.append(element)
        current = current.get(element) if isinstance(current, dict) else None
    return ".".join(parts)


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
    if isinstance(node, ButtonNode | GridNode):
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
        if isinstance(action, MessageAction):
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
    return list(dict.fromkeys(errors))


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
    spec = _as_dict(raw.get("spec"))
    if isinstance(spec, str):
        return None
    title = str(raw.get("title") or spec.get("title") or "Widget")
    return title, {**spec, "title": title}
