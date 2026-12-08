"""Run a widget spec: state, templates, and actions. Pure Python, deterministic."""

import copy
import random
import re
from typing import Any

from agent_project.consts import (
    WIDGET_MAX_ACTIONS_PER_EVENT,
    WIDGET_MAX_LIST_ITEMS,
    WIDGET_MAX_STRING_CHARS,
)
from agent_project.widget_expr import ExprError, evaluate
from agent_project.widget_spec import (
    Action,
    AddAction,
    AppendAction,
    ButtonNode,
    ClearAction,
    GameOverAction,
    GridNode,
    IfAction,
    InputNode,
    InsertAction,
    MessageAction,
    PopAction,
    RandomIntAction,
    RemoveAction,
    SelectNode,
    SetAction,
    SliderNode,
    StartTickAction,
    StopTickAction,
    ToggleAction,
    ToggleNode,
    WidgetSpec,
    walk_nodes,
)

_TEMPLATE = re.compile(r"\{([^{}]+)\}")
_SCALARS = (int, float, str)


class WidgetError(ValueError):
    """A spec problem with a JSON-pointer-like location the model can fix."""

    def __init__(self, message: str, location: str = "") -> None:
        super().__init__(f"{location}: {message}" if location else message)
        self.message = message
        self.location = location


def kind_of(value: Any) -> str:
    if isinstance(value, bool):
        return "bool"
    if isinstance(value, int | float):
        return "number"
    if isinstance(value, str):
        return "text"
    return "list"


class WidgetRuntime:
    """Holds the state of one widget and applies events to it."""

    def __init__(self, spec: WidgetSpec, rng: random.Random | None = None) -> None:
        self.spec = spec
        self.state: dict[str, Any] = copy.deepcopy(spec.state)
        self.nodes = dict(walk_nodes(spec.root))
        self._rng = rng or random.Random()
        self._budget = 0
        self.ticking = True

    def scope(self, extra: dict[str, Any] | None = None) -> dict[str, Any]:
        return {**self.state, "state": self.state, **(extra or {})}

    def value_of(self, expression: str, extra: dict[str, Any] | None = None) -> Any:
        return evaluate(expression, self.scope(extra))

    def render(self, template: str, extra: dict[str, Any] | None = None) -> str:
        """Fill `{expr}` placeholders from the state (and r, c in a grid)."""

        def fill(match: re.Match[str]) -> str:
            return _format(self.value_of(match.group(1), extra))

        try:
            return _TEMPLATE.sub(fill, template)
        except ExprError as error:
            raise WidgetError(str(error)) from error

    def dispatch(self, path: str, event: str, value: Any = None) -> list[str]:
        """Apply one UI event. Returns transient messages for the widget."""
        node = self.nodes.get(path)
        if node is None:
            raise WidgetError("Unknown widget node.", path)
        self._budget = 0
        messages: list[str] = []
        if event == "click" and isinstance(node, ButtonNode):
            self._run(node.on_click, f"{path}.on_click", {}, messages)
        elif event == "click" and isinstance(node, GridNode):
            row, col = value
            extra = {"r": row, "c": col}
            self._run(node.on_click, f"{path}.on_click", extra, messages)
        elif event == "change" and isinstance(
            node, InputNode | SliderNode | ToggleNode | SelectNode
        ):
            self._assign(node.bind, _coerce(node, value), path)
        elif event == "submit" and isinstance(node, InputNode):
            self._assign(node.bind, _coerce(node, value), path)
            self._run(node.on_submit, f"{path}.on_submit", {}, messages)
        else:
            raise WidgetError(f"{event} does not apply to this node.", path)
        return messages

    def tick(self, *, force: bool = False) -> list[str]:
        """Run the tick actions once if the widget is running. Returns messages."""
        tick = self.spec.tick
        if tick is None:
            return []
        if not force:
            if not self.ticking or not self._eval(tick.running, {}, "tick.running"):
                return []
        return self._run_event(tick.actions, "tick.actions")

    def press(self, key: str) -> list[str]:
        """Run the actions bound to a key. Unbound keys do nothing."""
        actions = self.spec.keys.get(key)
        if actions is None:
            return []
        return self._run_event(actions, f"keys.{key}")

    def _run_event(self, actions: list[Action], base: str) -> list[str]:
        self._budget = 0
        messages: list[str] = []
        self._run(actions, base, {}, messages)
        return messages

    def _run(
        self,
        actions: list[Action],
        base: str,
        extra: dict[str, Any],
        messages: list[str],
    ) -> None:
        for index, action in enumerate(actions):
            where = f"{base}[{index}]"
            self._budget += 1
            if self._budget > WIDGET_MAX_ACTIONS_PER_EVENT:
                raise WidgetError(
                    f"One event ran more than {WIDGET_MAX_ACTIONS_PER_EVENT} actions.",
                    where,
                )
            self._apply(action, where, extra, messages)

    def _apply(
        self,
        action: Action,
        where: str,
        extra: dict[str, Any],
        messages: list[str],
    ) -> None:
        if isinstance(action, IfAction):
            cond = self._eval(action.cond, extra, f"{where}.cond")
            branch, name = (action.then, "then") if cond else (action.else_, "else")
            self._run(branch, f"{where}.{name}", extra, messages)
        elif isinstance(action, MessageAction):
            messages.append(self._render_at(action.text, extra, f"{where}.text"))
        elif isinstance(action, GameOverAction):
            messages.append(self._render_at(action.text, extra, f"{where}.text"))
            self.ticking = False
        elif isinstance(action, StartTickAction):
            self.ticking = True
        elif isinstance(action, StopTickAction):
            self.ticking = False
        elif isinstance(action, PopAction):
            self._pop(action, where)
        elif isinstance(action, InsertAction):
            value = self._eval(action.expr, extra, f"{where}.expr")
            self._insert(action, value, where)
        elif isinstance(action, RemoveAction):
            value = self._eval(action.expr, extra, f"{where}.expr")
            self._remove(action.key, value, where)
        elif isinstance(action, ToggleAction):
            self._need(action.key, "bool", where)
            self.state[action.key] = not self.state[action.key]
        elif isinstance(action, ClearAction):
            self._clear(action, where)
        elif isinstance(action, RandomIntAction):
            self._random(action, where)
        elif isinstance(action, SetAction):
            value = self._eval(action.expr, extra, f"{where}.expr")
            self._assign(action.key, value, where)
        elif isinstance(action, AddAction):
            value = self._eval(action.expr, extra, f"{where}.expr")
            self._add(action.key, value, where)
        elif isinstance(action, AppendAction):
            value = self._eval(action.expr, extra, f"{where}.expr")
            self._append(action.key, value, where)

    def _eval(self, expression: str, extra: dict[str, Any], where: str) -> Any:
        try:
            return self.value_of(expression, extra)
        except ExprError as error:
            raise WidgetError(str(error), where) from error

    def _render_at(self, text: str, extra: dict[str, Any], where: str) -> str:
        try:
            return self.render(text, extra)
        except WidgetError as error:
            raise WidgetError(error.message, where) from error

    def _need(self, key: str, kind: str, where: str) -> None:
        if key not in self.state:
            raise WidgetError(f"Unknown state key {key}.", where)
        actual = kind_of(self.state[key])
        if actual != kind:
            raise WidgetError(f"{key} is {actual}, this action needs {kind}.", where)

    def _assign(self, key: str, value: Any, where: str) -> None:
        if key not in self.state:
            raise WidgetError(f"Unknown state key {key}.", where)
        expected = kind_of(self.state[key])
        if kind_of(value) != expected:
            raise WidgetError(f"{key} is {expected}, got {kind_of(value)}.", where)
        self.state[key] = _clip(value)

    def _add(self, key: str, value: Any, where: str) -> None:
        current = self.state.get(key)
        kind = kind_of(current)
        if key not in self.state or kind not in ("number", "text"):
            raise WidgetError(f"{key} must be a number or text to use add.", where)
        if kind_of(value) != kind:
            raise WidgetError(f"{key} is {kind}, got {kind_of(value)}.", where)
        self.state[key] = _clip(current + value)

    def _append(self, key: str, value: Any, where: str) -> None:
        self._need(key, "list", where)
        _need_list_item(value, where)
        items = [*self.state[key], value]
        self.state[key] = items[-WIDGET_MAX_LIST_ITEMS:]

    def _pop(self, action: PopAction, where: str) -> None:
        self._need(action.key, "list", where)
        items = list(self.state[action.key])
        if not items:
            raise WidgetError(f"{action.key} is empty, nothing to pop.", where)
        items.pop(action.index)
        self.state[action.key] = items

    def _insert(self, action: InsertAction, value: Any, where: str) -> None:
        self._need(action.key, "list", where)
        _need_list_item(value, where)
        items = list(self.state[action.key])
        if action.index > len(items):
            raise WidgetError(
                f"index {action.index} is past the end of the list.", where
            )
        items.insert(action.index, value)
        self.state[action.key] = items[:WIDGET_MAX_LIST_ITEMS]

    def _remove(self, key: str, value: Any, where: str) -> None:
        self._need(key, "list", where)
        items = list(self.state[key])
        if value in items:
            items.remove(value)
        self.state[key] = items

    def _clear(self, action: ClearAction, where: str) -> None:
        if action.key not in self.state:
            raise WidgetError(f"Unknown state key {action.key}.", where)
        kind = kind_of(self.state[action.key])
        empty = {"list": [], "text": "", "number": 0, "bool": False}[kind]
        self.state[action.key] = empty

    def _random(self, action: RandomIntAction, where: str) -> None:
        self._need(action.key, "number", where)
        if action.lo > action.hi:
            raise WidgetError("lo must not exceed hi.", where)
        self.state[action.key] = self._rng.randint(action.lo, action.hi)


def _need_list_item(value: Any, where: str) -> None:
    """A list holds numbers, text, or one inner list of those (a [r, c] pair)."""
    inner = value if isinstance(value, list) else [value]
    for item in inner:
        if isinstance(item, bool) or not isinstance(item, _SCALARS):
            raise WidgetError("A list holds text, numbers, or [a, b] pairs.", where)


def _clip(value: Any) -> Any:
    if isinstance(value, str):
        return value[:WIDGET_MAX_STRING_CHARS]
    if isinstance(value, list):
        return value[-WIDGET_MAX_LIST_ITEMS:]
    return value


def _format(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, float):
        return f"{value:g}"
    if isinstance(value, list):
        return ", ".join(_format(item) for item in value)
    return str(value)


def _coerce(node: InputNode | SliderNode | ToggleNode | SelectNode, value: Any) -> Any:
    if isinstance(node, ToggleNode):
        return bool(value)
    if isinstance(node, SliderNode):
        number = float(value)
        return int(number) if number.is_integer() and node.step.is_integer() else number
    text = str(value)
    if isinstance(node, SelectNode) and text not in node.options:
        raise WidgetError(f"{text} is not one of the options.")
    return text
