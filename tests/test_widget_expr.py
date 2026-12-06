import pytest

from agent_project.widget_expr import ExprError, evaluate

SCOPE = {"x": 3, "name": "ab", "items": [1, 2, 3], "state": {"x": 3}}


@pytest.mark.parametrize(
    ("expression", "expected"),
    [
        ("x + 4", 7),
        ("x ** 2", 9),
        ("state.x * 2", 6),
        ("'hi' if x > 2 else 'lo'", "hi"),
        ("min(x, 1)", 1),
        ("len(items)", 3),
        ("items[1]", 2),
        ("name + 'c'", "abc"),
        ("x in items", True),
        ("not x", False),
    ],
)
def test_allowed(expression, expected):
    assert evaluate(expression, SCOPE) == expected


@pytest.mark.parametrize(
    "expression",
    [
        "__import__('os')",
        "x.__class__",
        "name.upper()",
        "open('f')",
        "(lambda: 1)()",
        "2 ** 9999",
        "'a' * 100000",
        "x +",
        "unknown + 1",
        "items[9]",
        "1 / 0",
        "x" * 300,
        "[i for i in items]",
    ],
)
def test_rejected(expression):
    with pytest.raises(ExprError):
        evaluate(expression, SCOPE)


def test_arithmetic_only_rejects_names():
    assert evaluate("1 + 2 * 3", {}, arithmetic_only=True) == 7
    with pytest.raises(ExprError):
        evaluate("x + 1", SCOPE, arithmetic_only=True)


def test_int_of_typed_text_never_raises():
    assert evaluate("int(name)", SCOPE) == 0
    assert evaluate("int('12')", SCOPE) == 12
    assert evaluate("int('3.9')", SCOPE) == 3
