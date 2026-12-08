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


def test_slices_functions_and_literals() -> None:
    scope = {"state": {}, "body": [[1, 2], [3, 4], [5, 6]]}
    assert evaluate("body[1:]", scope) == [[3, 4], [5, 6]]
    assert evaluate("body[:-1]", scope) == [[1, 2], [3, 4]]
    assert evaluate("head(body)", scope) == [1, 2]
    assert evaluate("last(body)", scope) == [5, 6]
    assert evaluate("contains(body, [3, 4])", scope) is True
    assert evaluate("wrap(-1, 5)", scope) == 4
    assert evaluate("float('2.5') * 2", scope) == 5.0
    assert evaluate("true and not false", scope) is True


def test_slice_bounds_must_be_whole_numbers() -> None:
    import pytest

    from agent_project.widget_expr import ExprError

    with pytest.raises(ExprError):
        evaluate("body['a':]", {"state": {}, "body": [1]})


def test_unsupported_syntax_message_is_not_the_arithmetic_noise() -> None:
    import pytest

    from agent_project.widget_expr import ExprError

    with pytest.raises(ExprError) as error:
        evaluate("[x for x in body]", {"state": {}, "body": [1]})
    assert "arithmetic" not in str(error.value)
    assert "functions" in str(error.value)


def test_quoted_numbers_and_button_text_are_forgiven() -> None:
    from agent_project.widget_check import validate_spec

    spec = {
        "state": {"count": "0", "on": "false", "name": "Ann"},
        "root": {
            "type": "column",
            "children": [
                {
                    "type": "button",
                    "text": "+1",
                    "on_click": [{"op": "add", "key": "count", "expr": "1"}],
                },
                {
                    "type": "button",
                    "label": "Flip",
                    "on_click": [{"op": "toggle", "key": "on"}],
                },
            ],
        },
    }
    parsed, errors = validate_spec(spec)
    assert errors == []
    assert parsed is not None
    assert parsed.state == {"count": 0, "on": False, "name": "Ann"}


def test_model_quote_tokens_and_value_alias_are_repaired() -> None:
    from agent_project.widget_check import validate_spec

    raw = (
        '{state:{n:0},root:{type:<|"|>column<|"|>,children:[{type:<|"|>button<|"|>,'
        'label:<|"|>Go<|"|>,on_click:[{op:<|"|>set<|"|>,key:<|"|>n<|"|>,value:5},'
        '{op:<|"|>random_int<|"|>,key:<|"|>n<|"|>,value:9}]}]}}'
    )
    parsed, errors = validate_spec(raw)
    assert errors == []
    assert parsed is not None


def test_broken_json_reports_where() -> None:
    from agent_project.widget_check import validate_spec

    _spec, errors = validate_spec('{"state": {}, "root": }')
    assert "at character" in errors[0]


def test_loose_json_drops_extra_closers_and_adds_missing_ones() -> None:
    from agent_project.widget_normalise import loads_loose

    assert loads_loose('{"a": [1, {"b": 2}]}]}') == {"a": [1, {"b": 2}]}
    assert loads_loose('{"a": [1, {"b": "x]"') == {"a": [1, {"b": "x]"}]}
