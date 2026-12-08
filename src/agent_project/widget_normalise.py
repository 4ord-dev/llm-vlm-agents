"""Forgive the slips small models make most, before a spec is validated.

Numbers and booleans written as quoted text in `state`, a button given `text`
instead of `label`, an action given `value` instead of `expr`, a root without
a type, and a spec sent as a string in a model's own quote style (`<|"|>`
tokens, bare keys).
Anything else is still reported as an error.
"""

import copy
import json
import re
from typing import Any

_NUMBER = re.compile(r"^-?\d+(\.\d+)?$")
_BOOLEANS = {"true": True, "false": False}
_CLOSERS = {"{": "}", "[": "]"}
_EXPR_OPS = {"set", "add", "append", "insert", "remove"}
_QUOTE_TOKEN = '<|"|>'
_BARE_KEY = re.compile(r"([{,]\s*)([A-Za-z_]\w*)\s*:")


def loads_loose(text: str) -> Any:
    """json.loads, retried with model quote tokens, bare keys and brackets repaired.

    Extra text after the first complete object is dropped, and closers that
    were never written are added at the end.
    """
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        repaired = _BARE_KEY.sub(r'\1"\2":', text.replace(_QUOTE_TOKEN, '"'))
    try:
        return json.JSONDecoder().raw_decode(repaired.lstrip())[0]
    except json.JSONDecodeError:
        return json.loads(repaired + _missing_closers(repaired))


def _missing_closers(text: str) -> str:
    """The closing brackets still owed at the end of `text`, strings skipped."""
    stack: list[str] = []
    in_string = escaped = False
    for char in text:
        if in_string:
            escaped = char == "\\" and not escaped
            in_string = in_string and (char != '"' or escaped)
            continue
        if char == '"':
            in_string = True
        elif char in _CLOSERS:
            stack.append(_CLOSERS[char])
        elif stack and char == stack[-1]:
            stack.pop()
    return "".join(reversed(stack))


def normalise_spec(
    data: dict[str, Any], notes: list[str] | None = None
) -> dict[str, Any]:
    """A copy of the raw spec with quoted numbers/booleans and button text fixed.

    Rewrites worth telling the model about are appended to `notes`.
    """
    result = copy.deepcopy(data)
    state = result.get("state")
    if isinstance(state, dict):
        result["state"] = {key: _unquote(value) for key, value in state.items()}
    root = result.get("root")
    if isinstance(root, dict) and "type" not in root and "children" in root:
        root["type"] = "column"
    _fix_tick(result)
    _fix_nodes(result, notes if notes is not None else [])
    return result


_TICK_FIELDS = ("interval_ms", "running", "actions")
_NUMERIC_FIELDS = ("rows", "cols", "interval_ms", "index", "lo", "hi")


def _as_actions(value: Any) -> Any:
    """A lone action becomes a one-item list."""
    return [value] if isinstance(value, dict) else value


def _fix_tick(result: dict[str, Any]) -> None:
    """Lift top-level tick fields into `tick`; wrap bare actions in a list."""
    lifted = {key: result.pop(key) for key in _TICK_FIELDS if key in result}
    tick = result.get("tick")
    if isinstance(tick, list):
        tick = {"actions": tick}
    elif isinstance(tick, dict) and "op" in tick:
        tick = {"actions": [tick]}
    if lifted:
        tick = {**lifted, **(tick if isinstance(tick, dict) else {})}
    if isinstance(tick, dict) and "actions" in tick:
        tick["actions"] = _as_actions(tick["actions"])
    if tick is not None:
        result["tick"] = tick
    keys = result.get("keys")
    if isinstance(keys, dict):
        result["keys"] = {name: _as_actions(item) for name, item in keys.items()}


def _unquote(value: Any) -> Any:
    if not isinstance(value, str):
        return value
    if value.lower() in _BOOLEANS:
        return _BOOLEANS[value.lower()]
    if _NUMBER.match(value):
        return float(value) if "." in value else int(value)
    return value


def _fix_nodes(node: Any, notes: list[str]) -> None:
    if isinstance(node, list):
        for item in node:
            _fix_nodes(item, notes)
        return
    if not isinstance(node, dict):
        return
    if node.get("type") == "button" and "label" not in node and "text" in node:
        node["label"] = node.pop("text")
    _fix_action(node, notes)
    for value in node.values():
        if isinstance(value, dict | list):
            _fix_nodes(value, notes)


def _fix_action(action: dict[str, Any], notes: list[str]) -> None:
    for field in _NUMERIC_FIELDS:
        if isinstance(action.get(field), str):
            action[field] = _unquote(action[field])
    _fix_conditional(action, notes)
    op = action.get("op")
    if op == "random_int" and "value" in action and "hi" not in action:
        action.setdefault("lo", 0)
        action["hi"] = action.pop("value")
    elif op in _EXPR_OPS and "value" in action and "expr" not in action:
        action["expr"] = _as_expression(action.pop("value"))


def _fix_conditional(action: dict[str, Any], notes: list[str]) -> None:
    """A set/add with `cond` plus then/else is an `if` the model mislabelled.

    With action lists it becomes an `if`; with plain values, a `set` of a
    ternary expression.
    """
    op = action.get("op")
    if op in (None, "if") or "cond" not in action:
        return
    if "then" not in action and "else" not in action:
        return
    key = action.get("key")
    if _is_plain(action.get("then")) and _is_plain(action.get("else", key)) and key:
        yes = _as_expression(action["then"])
        no = _as_expression(action.get("else", key))
        condition = action["cond"]
        for field in ("then", "else", "cond", "value"):
            action.pop(field, None)
        action["op"] = "set"
        action["expr"] = f"({yes}) if ({condition}) else ({no})"
        notes.append(f"normalised: {op}+cond+values \u2192 set with if/else expression")
        return
    action["op"] = "if"
    action.pop("key", None)
    action.pop("expr", None)
    notes.append(f"normalised: {op}+cond \u2192 if")


def _is_plain(value: Any) -> bool:
    """A literal or expression string, not an action list or an action."""
    return isinstance(value, str | int | float | bool)


def _as_expression(value: Any) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    return value if isinstance(value, str) else json.dumps(value)
