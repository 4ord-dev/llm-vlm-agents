"""Tiny expression language for widget specs. A whitelist over `ast`, no eval()."""

import ast
import operator
from collections.abc import Callable, Mapping
from typing import Any

from agent_project.consts import (
    MAX_CALC_POW,
    WIDGET_MAX_CALL_ARGS,
    WIDGET_MAX_EXPR_CHARS,
    WIDGET_MAX_INT_BITS,
    WIDGET_MAX_INTERMEDIATE,
)

_STATE = "state"
_LITERALS = {"true": True, "false": False}
_NUMBER = (int, float)
_BINOPS: dict[type, Callable[[Any, Any], Any]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
}
_COMPARES: dict[type, Callable[[Any, Any], bool]] = {
    ast.Eq: operator.eq,
    ast.NotEq: operator.ne,
    ast.Lt: operator.lt,
    ast.LtE: operator.le,
    ast.Gt: operator.gt,
    ast.GtE: operator.ge,
    ast.In: lambda left, right: left in right,
    ast.NotIn: lambda left, right: left not in right,
}


def _to_int(value: Any) -> int:
    """int() that reads typed text: anything that is not a number becomes 0."""
    try:
        return int(float(value)) if isinstance(value, str) else int(value)
    except (ValueError, OverflowError):
        return 0


def _to_float(value: Any) -> float:
    """float() that reads typed text: anything that is not a number becomes 0."""
    try:
        return float(value)
    except (ValueError, TypeError, OverflowError):
        return 0.0


def _head(items: list[Any]) -> Any:
    if not isinstance(items, list) or not items:
        raise ExprError("head needs a list with at least one item.")
    return items[0]


def _last(items: list[Any]) -> Any:
    if not isinstance(items, list) or not items:
        raise ExprError("last needs a list with at least one item.")
    return items[-1]


def _contains(items: list[Any], value: Any) -> bool:
    if not isinstance(items, list):
        raise ExprError("contains needs a list first.")
    return value in items


def _wrap(value: int | float, size: int | float) -> int | float:
    if not size:
        raise ExprError("wrap needs a size above zero.")
    return value % size


FUNCTIONS: dict[str, Callable[..., Any]] = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "len": len,
    "str": str,
    "int": _to_int,
    "float": _to_float,
    "head": _head,
    "last": _last,
    "contains": _contains,
    "wrap": _wrap,
}
_ARITHMETIC_NODES = (
    ast.Expression,
    ast.Constant,
    ast.UnaryOp,
    ast.UAdd,
    ast.USub,
    ast.BinOp,
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.Div,
    ast.FloorDiv,
    ast.Mod,
    ast.Pow,
)
_FULL_NODES = _ARITHMETIC_NODES + (
    ast.Name,
    ast.Load,
    ast.Attribute,
    ast.Not,
    ast.BoolOp,
    ast.And,
    ast.Or,
    ast.Compare,
    ast.IfExp,
    ast.Call,
    ast.Subscript,
    ast.Slice,
    ast.List,
    *_COMPARES,
)


class ExprError(ValueError):
    """The expression is not allowed or failed. The text is owner-facing."""


def check_expr(expression: str, names: set[str], *, arithmetic_only: bool = False):
    """Parse and validate an expression without running it."""
    tree = _parse(expression)
    _validate(tree, names, arithmetic_only)
    return tree


def evaluate(
    expression: str,
    scope: Mapping[str, Any],
    *,
    arithmetic_only: bool = False,
) -> Any:
    """Evaluate an expression. `scope` holds names and the `state` mapping."""
    names = {name for name in scope if name != _STATE}
    tree = check_expr(expression, names, arithmetic_only=arithmetic_only)
    try:
        return _eval(tree.body, scope)
    except ExprError:
        raise
    except ZeroDivisionError as error:
        raise ExprError("Division by zero.") from error
    except (TypeError, ValueError, OverflowError, IndexError) as error:
        raise ExprError(f"The expression failed: {error}.") from error


def _parse(expression: str) -> ast.Expression:
    if not isinstance(expression, str) or not expression.strip():
        raise ExprError("The expression is empty.")
    if len(expression) > WIDGET_MAX_EXPR_CHARS:
        raise ExprError("That expression is too long.")
    try:
        return ast.parse(expression.strip(), mode="eval")
    except SyntaxError as error:
        raise ExprError(f"Syntax error: {error.msg}.") from error


def _validate(tree: ast.AST, names: set[str], arithmetic_only: bool) -> None:
    allowed = _ARITHMETIC_NODES if arithmetic_only else _FULL_NODES
    for node in ast.walk(tree):
        if arithmetic_only and isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, _NUMBER):
                raise ExprError("Only arithmetic is available.")
        if not isinstance(node, allowed):
            raise ExprError(_not_allowed(node, arithmetic_only))
        if isinstance(node, ast.Name):
            _validate_name(node, names)
        if isinstance(node, ast.Attribute):
            _validate_attribute(node)
        if isinstance(node, ast.Call):
            _validate_call(node)
        if isinstance(node, ast.Constant) and not isinstance(
            node.value, int | float | str | bool | type(None)
        ):
            raise ExprError("That constant is not allowed.")


def _not_allowed(node: ast.AST, arithmetic_only: bool) -> str:
    if arithmetic_only:
        return "Only arithmetic is available."
    return (
        f"{type(node).__name__} syntax is not available. Use state names, "
        "+ - * / // % **, comparisons, and, or, not, x if c else y, list[i], "
        f"list[a:b], [a, b] and these functions: {', '.join(FUNCTIONS)}."
    )


def _validate_name(node: ast.Name, names: set[str]) -> None:
    if node.id in FUNCTIONS or node.id == _STATE or node.id in names:
        return
    if node.id in _LITERALS:
        return
    raise ExprError(f"Unknown name {node.id}.")


def _validate_attribute(node: ast.Attribute) -> None:
    if not (isinstance(node.value, ast.Name) and node.value.id == _STATE):
        raise ExprError("Only state.<key> attributes are allowed.")


def _validate_call(node: ast.Call) -> None:
    if not isinstance(node.func, ast.Name) or node.func.id not in FUNCTIONS:
        raise ExprError(f"Only these functions exist: {', '.join(FUNCTIONS)}.")
    if node.keywords or len(node.args) > WIDGET_MAX_CALL_ARGS:
        raise ExprError("Use positional arguments only, at most three.")


def _eval(node: ast.AST, scope: Mapping[str, Any]) -> Any:
    if isinstance(node, ast.Constant):
        return node.value
    if isinstance(node, ast.Name):
        return _name(node.id, scope)
    if isinstance(node, ast.Attribute):
        return _state_key(node.attr, scope)
    if isinstance(node, ast.List):
        return [_eval(item, scope) for item in node.elts]
    if isinstance(node, ast.UnaryOp):
        return _unary(node, scope)
    if isinstance(node, ast.BinOp):
        return _bounded(_binary(node, scope))
    if isinstance(node, ast.BoolOp):
        return _boolean(node, scope)
    if isinstance(node, ast.Compare):
        return _compare(node, scope)
    if isinstance(node, ast.IfExp):
        branch = node.body if _eval(node.test, scope) else node.orelse
        return _eval(branch, scope)
    if isinstance(node, ast.Call):
        return _call(node, scope)
    if isinstance(node, ast.Subscript):
        return _index(node, scope)
    raise ExprError("Only arithmetic is available.")


def _name(name: str, scope: Mapping[str, Any]) -> Any:
    if name in scope and name != _STATE:
        return scope[name]
    if name in _LITERALS:
        return _LITERALS[name]
    raise ExprError(f"Unknown name {name}.")


def _state_key(key: str, scope: Mapping[str, Any]) -> Any:
    state = scope.get(_STATE) or {}
    if key not in state:
        raise ExprError(f"Unknown state key {key}.")
    return state[key]


def _unary(node: ast.UnaryOp, scope: Mapping[str, Any]) -> Any:
    value = _eval(node.operand, scope)
    if isinstance(node.op, ast.Not):
        return not value
    if isinstance(node.op, ast.USub):
        return -value
    return +value


def _binary(node: ast.BinOp, scope: Mapping[str, Any]) -> Any:
    left = _eval(node.left, scope)
    right = _eval(node.right, scope)
    if isinstance(node.op, ast.Pow):
        if not (isinstance(left, _NUMBER) and isinstance(right, _NUMBER)):
            raise ExprError("Powers need numbers.")
        if abs(right) > MAX_CALC_POW:
            raise ExprError("That power is too large.")
        return left**right
    return _BINOPS[type(node.op)](left, right)


def _bounded(value: Any) -> Any:
    if isinstance(value, int) and value.bit_length() > WIDGET_MAX_INT_BITS:
        raise ExprError("That number is too large.")
    if isinstance(value, str | list) and len(value) > WIDGET_MAX_INTERMEDIATE:
        raise ExprError("That result is too long.")
    return value


def _boolean(node: ast.BoolOp, scope: Mapping[str, Any]) -> Any:
    is_and = isinstance(node.op, ast.And)
    result: Any = None
    for item in node.values:
        result = _eval(item, scope)
        if bool(result) != is_and:
            return result
    return result


def _compare(node: ast.Compare, scope: Mapping[str, Any]) -> bool:
    left = _eval(node.left, scope)
    for op, comparator in zip(node.ops, node.comparators, strict=True):
        right = _eval(comparator, scope)
        if not _COMPARES[type(op)](left, right):
            return False
        left = right
    return True


def _call(node: ast.Call, scope: Mapping[str, Any]) -> Any:
    name = node.func.id if isinstance(node.func, ast.Name) else ""
    args = [_eval(arg, scope) for arg in node.args]
    return FUNCTIONS[name](*args)


def _slice(target: Any, node: ast.Slice, scope: Mapping[str, Any]) -> Any:
    if not isinstance(target, list | str) or node.step is not None:
        raise ExprError("Only list[a:b] slices are available.")
    bounds = [
        None if part is None else _eval(part, scope)
        for part in (node.lower, node.upper)
    ]
    if any(item is not None and not _is_int(item) for item in bounds):
        raise ExprError("Slice bounds must be whole numbers.")
    return target[slice(*bounds)]


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def _index(node: ast.Subscript, scope: Mapping[str, Any]) -> Any:
    target = _eval(node.value, scope)
    if isinstance(node.slice, ast.Slice):
        return _slice(target, node.slice, scope)
    position = _eval(node.slice, scope)
    if not isinstance(target, list | str) or not isinstance(position, int):
        raise ExprError("Only list[int] indexing is available.")
    if isinstance(position, bool) or not -len(target) <= position < len(target):
        raise ExprError("The list index is out of range.")
    return target[position]
