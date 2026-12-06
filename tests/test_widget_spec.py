import copy
import random

import pytest
from widget_fixtures import GUESS_SPEC

from agent_project.consts import WIDGET_MAX_ACTIONS_PER_EVENT, WIDGET_MAX_NODES
from agent_project.widget_check import validate_spec, widget_request
from agent_project.widget_runtime import WidgetError, WidgetRuntime


def _runtime(spec_data=GUESS_SPEC):
    spec, errors = validate_spec(spec_data)
    assert not errors
    return WidgetRuntime(spec, random.Random(1))


def test_guess_spec_valid():
    spec, errors = validate_spec(GUESS_SPEC)
    assert spec is not None and errors == []


def test_guess_flow():
    runtime = _runtime()
    runtime.dispatch("root.children[1]", "submit", "3")
    assert runtime.state["hint"] == "Higher" and runtime.state["tries"] == 1
    runtime.dispatch("root.children[1]", "submit", "7")
    assert runtime.state["hint"] == "Correct!"
    runtime.dispatch("root.children[2]", "click")
    assert 1 <= runtime.state["secret"] <= 10 and runtime.state["tries"] == 0
    assert runtime.render("{hint}/{tries}") == "Correct!/0"


def test_json_string_spec_accepted():
    import json

    spec, errors = validate_spec(json.dumps(GUESS_SPEC))
    assert spec is not None and errors == []


@pytest.mark.parametrize(
    ("mutate", "fragment"),
    [
        (
            lambda d: d["root"]["children"][2]["on_click"].append({"op": "run"}),
            "on_click",
        ),
        (
            lambda d: d["root"]["children"][0].update(text="{nope}"),
            "root.children[0].text",
        ),
        (
            lambda d: d["root"]["children"][1].update(bind="missing"),
            "unknown state key",
        ),
        (lambda d: d["root"]["children"][1].update(bind="secret"), "needs text"),
        (lambda d: d["state"].update(min=1), "reserved"),
        (lambda d: d["root"]["children"][2]["on_click"][1].update(key="zzz"), "zzz"),
        (
            lambda d: d["root"]["children"][1]["on_submit"][0].update(expr="__x__"),
            "expr",
        ),
        (lambda d: d["root"].update(extra=1), "extra"),
    ],
)
def test_invalid_specs_have_locations(mutate, fragment):
    data = copy.deepcopy(GUESS_SPEC)
    mutate(data)
    spec, errors = validate_spec(data)
    assert spec is None
    assert any(fragment in error for error in errors), errors


def test_dry_run_catches_runtime_type_errors():
    data = copy.deepcopy(GUESS_SPEC)
    data["root"]["children"][2]["on_click"][1] = {
        "op": "set",
        "key": "tries",
        "expr": "'text'",
    }
    spec, errors = validate_spec(data)
    assert spec is None
    assert any("on_click[1]" in error for error in errors)


def test_action_budget():
    data = {
        "state": {"n": 0},
        "root": {
            "type": "button",
            "label": "go",
            "on_click": [{"op": "add", "key": "n", "expr": "1"}] * 10,
        },
    }
    runtime = _runtime(data)
    assert runtime.dispatch("root", "click") == []
    assert runtime.state["n"] == 10
    assert WIDGET_MAX_ACTIONS_PER_EVENT >= 10


def test_node_limit():
    leaf = {"type": "divider"}
    data = {
        "state": {},
        "root": {"type": "column", "children": [leaf] * (WIDGET_MAX_NODES + 1)},
    }
    spec, errors = validate_spec(data)
    assert spec is None and errors


def test_unknown_node_event():
    with pytest.raises(WidgetError):
        _runtime().dispatch("root.children[0]", "click")


def test_widget_request_only_when_ok():
    args = {"title": "Guess", "spec": GUESS_SPEC}
    assert widget_request(args, '{"status": "invalid"}') is None
    title, spec = widget_request(args, '{"status": "ok"}')
    assert title == "Guess" and spec["root"]["type"] == "column"
