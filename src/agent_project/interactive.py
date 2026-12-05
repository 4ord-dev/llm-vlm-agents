"""Build a chat widget from agent code. Files, processes, and network stay closed."""

import ast
import json
import re
import types
from typing import Any

from textual import events
from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical
from textual.widget import Widget
from textual.widgets import Button, Input, Label, Static

from agent_project.consts import (
    HIDE_CODE_LABEL,
    INTERACTIVE_BUTTON_MIN_WIDTH,
    INTERACTIVE_ID_CHARS,
    INTERACTIVE_READOUT_ATTR,
    INTERACTIVE_REFRESH_LABEL,
    MAX_CALC_EXPR_CHARS,
    MAX_CALC_POW,
    MAX_INTERACTIVE_CODE_CHARS,
    MAX_INTERACTIVE_PER_TURN,
    MOUSE_RIGHT_BUTTON,
    RELOAD_HINT,
    SHOW_CODE_LABEL,
    STATUS_OK,
)
from agent_project.interactive_input import detect_input_methods


def interactive_request(arguments: Any, observation: str) -> tuple[str, str] | None:
    """(title, code) to render, only when Python accepted the widget code."""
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
    if not isinstance(raw, dict) or not raw.get("code"):
        return None
    title = str(raw.get("title") or result.get("title") or "Interactive")
    return title, str(raw["code"])


_ALLOWED_ROOTS = frozenset({"textual", "random", "math"})
_BANNED_CALLS = frozenset(
    {
        "exec",
        "open",
        "compile",
        "__import__",
        "getattr",
        "setattr",
        "delattr",
        "globals",
        "locals",
        "vars",
        "input",
        "breakpoint",
        "help",
        "exit",
        "quit",
        "dir",
    }
)
_ALLOWED_DUNDER = frozenset({"__init__"})
_ID_PATTERN = re.compile(r"[A-Za-z_][A-Za-z0-9_-]*")
_BINOPS = {
    ast.Add: lambda left, right: left + right,
    ast.Sub: lambda left, right: left - right,
    ast.Mult: lambda left, right: left * right,
    ast.Div: lambda left, right: left / right,
    ast.FloorDiv: lambda left, right: left // right,
    ast.Mod: lambda left, right: left % right,
}
_marked: dict[type, type] = {}
_shown = 0
_IMPORT_HINT = (
    "Import Button, Static, and Label from textual.widgets. "
    "Subclass Widget. eval() can only do arithmetic."
)


def reset_interactive_count() -> None:
    """Allow a new reply to show widgets up to the per-turn limit."""
    global _shown
    _shown = 0


def compile_interactive(
    code: str, *, count: bool = True
) -> tuple[type[Widget] | None, str | None]:
    """Return Interactive, or an owner-facing error. The code is not run on failure."""
    global _shown
    if count and _shown >= MAX_INTERACTIVE_PER_TURN:
        return None, "This reply already has the maximum number of interactive widgets."
    source = code.strip()
    if not source:
        return None, "The widget needs Python code."
    if len(source) > MAX_INTERACTIVE_CODE_CHARS:
        return None, "The widget code is too long."
    try:
        tree = ast.parse(source)
    except SyntaxError as error:
        return None, f"The widget code has a syntax error: {error.msg}."
    rejected = _reject(tree)
    if rejected:
        return None, rejected
    tree = _label_text(tree)
    if _assigns_widget_display(tree):
        tree = _RenameDisplay().visit(tree)
    ast.fix_missing_locations(tree)
    profile = detect_input_methods()
    namespace: dict[str, Any] = {
        "__name__": "interactive",
        "__builtins__": _builtins(),
        "INPUT_METHODS": tuple(profile["methods"]),
        "PREFERRED_POINTER": profile["preferred_pointer"],
        **_widget_names(),
    }
    try:
        exec(compile(tree, "<interactive>", "exec"), namespace)
    except Exception as error:
        text = str(error)
        if "cannot import name" in text:
            return None, f"{_IMPORT_HINT} ({text})"
        return None, f"The widget code failed: {text}."
    widget = _defined_widget(namespace)
    if widget is None:
        return None, _IMPORT_HINT
    if count:
        _shown += 1
    return widget, None


class InteractiveView(Vertical):
    """One live widget plus a control that reveals its source."""

    DEFAULT_CSS = f"""
    InteractiveView {{
        width: 1fr;
        height: auto;
        margin: 1 1 0 1;
        background: #0a0a0a;
        border: solid #c8c8c8;
        padding: 0 1 1 1;
    }}
    .interactive-title {{
        height: auto;
        color: #f5f5f5;
        margin: 0 0 1 0;
    }}
    .interactive-stage {{
        height: auto;
        width: 1fr;
        margin: 0 0 1 0;
        overflow-y: auto;
    }}
    .interactive-stage > * {{
        height: auto;
        width: 1fr;
    }}
    .interactive-stage Horizontal,
    .interactive-stage Vertical {{
        height: auto;
        width: 1fr;
    }}
    .interactive-stage Button {{
        min-width: {INTERACTIVE_BUTTON_MIN_WIDTH};
        width: 1fr;
    }}
    .interactive-stage Static,
    .interactive-stage Label {{
        width: 1fr;
        height: auto;
    }}
    .interactive-error {{
        height: auto;
        color: #ff7b72;
    }}
    Button.show-code {{
        width: auto;
        height: auto;
        min-width: 12;
        background: #2a2a2a;
        color: #f5f5f5;
        border: none;
        padding: 0 1;
        margin: 0 0 1 0;
        text-style: none;
        content-align: left middle;
    }}
    Button.show-code:hover {{
        color: #ffffff;
        background: #3a3a3a;
    }}
    .interactive-hint {{
        height: 1;
        color: #8a8a8a;
        margin: 0 0 1 0;
    }}
    .interactive-code {{
        height: auto;
        color: #8a8a8a;
        background: #000000;
        margin: 0 0 1 0;
    }}
    .interactive-menu {{
        display: none;
        height: auto;
        width: auto;
        background: #1a1a1a;
        border: solid #c8c8c8;
        padding: 0 0 1 0;
        margin: 0 0 1 0;
    }}
    Button.refresh-widget {{
        width: auto;
        height: auto;
        min-width: 12;
        background: #2a2a2a;
        color: #f5f5f5;
        border: none;
        padding: 0 1;
        text-style: none;
        content-align: left middle;
    }}
    Button.refresh-widget:hover {{
        color: #ffffff;
        background: #3a3a3a;
    }}
    """

    def __init__(self, title: str, code: str) -> None:
        super().__init__()
        self._title = title.strip() or "Interactive"
        self._code = code
        self._code_shown = False
        self.can_focus = True

    def compose(self) -> ComposeResult:
        yield Static(self._title, markup=False, classes="interactive-title")
        yield Static(RELOAD_HINT, markup=False, classes="interactive-hint")
        with Vertical(classes="interactive-menu"):
            yield Button(
                INTERACTIVE_REFRESH_LABEL,
                classes="refresh-widget",
                compact=True,
            )
        with Vertical(classes="interactive-stage"):
            yield from self._widget_pieces()
        yield Button(SHOW_CODE_LABEL, classes="show-code", compact=True)
        yield Static(self._code, markup=False, classes="interactive-code")

    def on_mount(self) -> None:
        self.query_one(".interactive-code", Static).display = False
        self._set_menu(False)

    def on_click(self, event: events.Click) -> None:
        if event.button == MOUSE_RIGHT_BUTTON:
            event.stop()
            self._set_menu(True)
            self.focus()
            return
        if self._menu_open() and not _click_in_menu(self, event):
            self._set_menu(False)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if event.button.has_class("refresh-widget"):
            event.stop()
            self._set_menu(False)
            self._reload()
            return
        if not event.button.has_class("show-code"):
            return
        event.stop()
        self._code_shown = not self._code_shown
        code = self.query_one(".interactive-code", Static)
        code.display = self._code_shown
        event.button.label = HIDE_CODE_LABEL if self._code_shown else SHOW_CODE_LABEL

    def _menu_open(self) -> bool:
        try:
            return bool(self.query_one(".interactive-menu").display)
        except Exception:
            return False

    def _set_menu(self, opened: bool) -> None:
        try:
            self.query_one(".interactive-menu").display = opened
        except Exception:
            return

    def _reload(self) -> None:
        stage = self.query_one(".interactive-stage", Vertical)
        stage.remove_children()
        stage.mount(*self._widget_pieces())

    def _widget_pieces(self) -> tuple[Widget, ...]:
        widget, error = compile_interactive(self._code, count=False)
        if error or widget is None:
            message = error or "The widget could not be built."
            return (Static(message, classes="interactive-error"),)
        view = widget()
        view.can_focus = True
        view.compose = _guard(view.compose)
        return (view,)


def _click_in_menu(view: InteractiveView, event: events.Click) -> bool:
    try:
        menu = view.query_one(".interactive-menu")
    except Exception:
        return False
    widget, _style = view.screen.get_widget_at(event.screen_x, event.screen_y)
    if widget is None:
        return False
    return menu in widget.ancestors_with_self


def _assigns_widget_display(tree: ast.AST) -> bool:
    for node in ast.walk(tree):
        if not isinstance(node, ast.Assign):
            continue
        for target in node.targets:
            if _self_display(target) and not _css_display(node.value):
                return True
    return False


def _self_display(node: ast.AST) -> bool:
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.value.id == "self"
        and node.attr == "display"
    )


def _css_display(node: ast.AST) -> bool:
    return isinstance(node, ast.Constant) and node.value in {"block", "none"}


class _RenameDisplay(ast.NodeTransformer):
    """self.display is Textual's show/hide switch. Keep a widget on another name."""

    def visit_Attribute(self, node: ast.Attribute) -> ast.AST:
        self.generic_visit(node)
        if _self_display(node):
            node.attr = INTERACTIVE_READOUT_ATTR
        return node


def _label_text(tree: ast.AST) -> ast.AST:
    """Button labels are rich text. Compare and add them as plain strings."""
    return _LabelText().visit(tree)


class _LabelText(ast.NodeTransformer):
    def visit_Compare(self, node: ast.Compare) -> ast.AST:
        self.generic_visit(node)
        for op, comparator in zip(node.ops, node.comparators, strict=False):
            if not isinstance(op, (ast.In, ast.NotIn)):
                continue
            text = isinstance(comparator, ast.Constant) and isinstance(
                comparator.value, str
            )
            if text:
                node.left = _as_str(node.left)
        return node


def _as_str(node: ast.AST) -> ast.AST:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "str"
    ):
        return node
    call = ast.Call(
        func=ast.Name(id="str", ctx=ast.Load()),
        args=[node],
        keywords=[],
    )
    return ast.copy_location(call, node)


def _reject(tree: ast.AST) -> str | None:
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if not _root_allowed(alias.name):
                    return "That import is not available to a chat widget."
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                return "That import is not available to a chat widget."
            if node.names and any(alias.name == "*" for alias in node.names):
                return "That import is not available to a chat widget."
            if not _root_allowed(node.module or ""):
                return "That import is not available to a chat widget."
        elif isinstance(node, ast.Call):
            called = _call_name(node.func)
            if called in _BANNED_CALLS:
                return f"{called} is not available to a chat widget."
        elif isinstance(node, ast.Attribute):
            if node.attr.startswith("__") and node.attr not in _ALLOWED_DUNDER:
                return "That attribute is not available to a chat widget."
        elif isinstance(node, (ast.Global, ast.Nonlocal)):
            return "That statement is not available to a chat widget."
    return None


def _root_allowed(module: str) -> bool:
    root = module.split(".", 1)[0]
    return root in _ALLOWED_ROOTS


def _call_name(node: ast.AST) -> str:
    if isinstance(node, ast.Name):
        return node.id
    if isinstance(node, ast.Attribute):
        return node.attr
    return ""


def _builtins() -> dict[str, Any]:
    return {
        "True": True,
        "False": False,
        "None": None,
        "abs": abs,
        "all": all,
        "any": any,
        "bool": bool,
        "dict": dict,
        "divmod": divmod,
        "enumerate": enumerate,
        "filter": filter,
        "float": float,
        "frozenset": frozenset,
        "int": int,
        "isinstance": isinstance,
        "issubclass": issubclass,
        "iter": iter,
        "len": len,
        "list": list,
        "map": map,
        "max": max,
        "min": min,
        "next": next,
        "object": object,
        "ord": ord,
        "pow": pow,
        "print": _silent_print,
        "range": range,
        "repr": repr,
        "reversed": reversed,
        "round": round,
        "set": set,
        "slice": slice,
        "sorted": sorted,
        "str": str,
        "sum": sum,
        "super": super,
        "tuple": tuple,
        "zip": zip,
        "eval": _safe_eval,
        "Exception": Exception,
        "ValueError": ValueError,
        "TypeError": TypeError,
        "KeyError": KeyError,
        "IndexError": IndexError,
        "StopIteration": StopIteration,
        "__build_class__": __build_class__,
        "__import__": _safe_import,
    }


def _silent_print(*_args: object, **_kwargs: object) -> None:
    return None


def _safe_import(
    name: str,
    globals: dict[str, Any] | None = None,
    locals: dict[str, Any] | None = None,
    fromlist: tuple[str, ...] = (),
    level: int = 0,
) -> Any:
    if level or not _root_allowed(name):
        raise ImportError("That import is not available to a chat widget.")
    module = __import__(name, globals, locals, fromlist, level)
    if name in {"textual.widgets", "textual.containers"}:
        return _proxy(module)
    if name == "textual.widget":
        return _alias_proxy(module, _widget_names())
    return module


def _defined_widget(namespace: dict[str, Any]) -> type[Widget] | None:
    named = namespace.get("Interactive")
    if _is_defined_widget(named):
        return named
    found: type[Widget] | None = None
    for value in namespace.values():
        if _is_defined_widget(value):
            found = value
    return found


def _is_defined_widget(value: object) -> bool:
    return (
        isinstance(value, type)
        and issubclass(value, Widget)
        and value is not Widget
        and value.__module__ == "interactive"
    )


def _guard(compose: Any) -> Any:
    def guarded() -> Any:
        try:
            yield from compose()
        except Exception as error:
            yield Static(str(error), classes="interactive-error")

    return guarded


def _widget_names() -> dict[str, type]:
    return {
        "Button": _mark(Button),
        "Static": _mark(Static),
        "Label": _mark(Label),
        "Input": _mark(Input),
        "Horizontal": _mark(Horizontal),
        "Vertical": _mark(Vertical),
        "Widget": Widget,
    }


def _alias_proxy(
    module: types.ModuleType, extra: dict[str, type]
) -> types.ModuleType:
    proxy = types.ModuleType(module.__name__, getattr(module, "__doc__", None))

    def __getattr__(item: str) -> Any:
        if item in extra:
            return extra[item]
        return getattr(module, item)

    proxy.__getattr__ = __getattr__  # type: ignore[attr-defined]
    return proxy


def _proxy(module: types.ModuleType) -> types.ModuleType:
    proxy = types.ModuleType(module.__name__, getattr(module, "__doc__", None))

    def __getattr__(item: str) -> Any:
        value = getattr(module, item)
        if isinstance(value, type) and issubclass(value, Widget):
            return _mark(value)
        return value

    proxy.__getattr__ = __getattr__  # type: ignore[attr-defined]
    return proxy


def _mark(cls: type) -> type:
    marked = _marked.get(cls)
    if marked is not None:
        return marked

    class Marked(cls):
        def __init__(self, *args: object, **kwargs: object) -> None:
            raw_id = kwargs.get("id")
            replace = isinstance(raw_id, str) and _ID_PATTERN.fullmatch(raw_id) is None
            if replace:
                kwargs["id"] = _safe_id(str(raw_id))
            super().__init__(*args, **kwargs)
            if replace:
                self._shown_id = raw_id

        @property
        def id(self) -> str | None:
            shown = getattr(self, "_shown_id", None)
            if isinstance(shown, str):
                return shown
            return super().id

        @property
        def renderable(self) -> object:
            return getattr(self, "content", None)

    Marked.__name__ = cls.__name__
    Marked.__qualname__ = cls.__qualname__
    # Textual records the class name while the body is still called Marked,
    # then caches styles by that name. Every wrapped widget would share one
    # cache entry, so Horizontal would be laid out like a Label.
    Marked._css_type_name = cls.__name__
    Marked._css_type_names = cls._css_type_names
    _marked[cls] = Marked
    return Marked


def _safe_id(value: str) -> str:
    chars: list[str] = []
    for char in value:
        if char.isascii() and (char.isalnum() or char in "_-"):
            chars.append(char)
            continue
        chars.append(f"x{ord(char):x}")
    cleaned = "".join(chars) or "key"
    if not cleaned[0].isalpha() and cleaned[0] != "_":
        cleaned = "k" + cleaned
    return cleaned[:INTERACTIVE_ID_CHARS]


def _safe_eval(expression: object) -> float | int:
    """Arithmetic only. Names, calls, and attributes stay closed."""
    text = expression if isinstance(expression, str) else str(expression)
    if len(text) > MAX_CALC_EXPR_CHARS:
        raise ValueError("That expression is too long.")
    try:
        tree = ast.parse(text, mode="eval")
    except SyntaxError as error:
        raise ValueError("That expression is not arithmetic.") from error
    return _eval_node(tree.body)


def _eval_node(node: ast.AST) -> float | int:
    if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
        value = _eval_node(node.operand)
        if isinstance(node.op, ast.USub):
            return -value
        return value
    if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
        left = _eval_node(node.left)
        right = _eval_node(node.right)
        return _BINOPS[type(node.op)](left, right)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Pow):
        return _power(_eval_node(node.left), _eval_node(node.right))
    raise ValueError("Only arithmetic is available.")


def _power(left: float | int, right: float | int) -> float | int:
    if abs(right) > MAX_CALC_POW:
        raise ValueError("That power is too large.")
    return left**right
