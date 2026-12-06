"""show_widget: Python validates first and tells the model exactly what to fix."""

import copy
import json

from widget_fixtures import GUESS_SPEC

from agent_project.consts import STATUS_INVALID, STATUS_OK, TOOL_SHOW_WIDGET
from agent_project.policy import PolicyState
from agent_project.tools import execute_tool, specs_for
from agent_project.widget_check import widget_request


def _names(policy: PolicyState) -> set[str]:
    return {spec["function"]["name"] for spec in specs_for(policy)}


def test_tool_always_offered_legacy_hidden_by_default():
    assert TOOL_SHOW_WIDGET in _names(PolicyState())
    assert "show_interactive" not in _names(PolicyState())


def test_valid_spec_is_accepted_without_echoing_it(store):
    result = execute_tool(
        store, TOOL_SHOW_WIDGET, {"title": "Guess", "spec": GUESS_SPEC}
    )
    assert result.status == STATUS_OK
    assert "secret" not in result.text


def test_invalid_spec_lists_locations(store):
    bad = copy.deepcopy(GUESS_SPEC)
    bad["root"]["children"][0]["text"] = "{nope}"
    result = execute_tool(store, TOOL_SHOW_WIDGET, {"title": "Guess", "spec": bad})
    assert result.status == STATUS_INVALID
    assert "root.children[0].text" in result.text


def test_ui_request_only_for_accepted(store):
    args = {"title": "Guess", "spec": GUESS_SPEC}
    ok = execute_tool(store, TOOL_SHOW_WIDGET, args)
    assert widget_request(args, ok.text)[0] == "Guess"
    bad_args = {"title": "x", "spec": {"root": {"type": "nope"}}}
    bad = execute_tool(store, TOOL_SHOW_WIDGET, bad_args)
    assert widget_request(bad_args, bad.text) is None
    assert widget_request(args, json.dumps({"status": "denied"})) is None


def test_error_list_is_capped(store):
    spec = {
        "state": {},
        "root": {
            "type": "column",
            "children": [{"type": "text", "text": "{a}{b}{c}"}] * 20,
        },
    }
    result = execute_tool(store, TOOL_SHOW_WIDGET, {"title": "t", "spec": spec})
    assert result.status == STATUS_INVALID
    assert result.text.count("\n- ") <= 9
