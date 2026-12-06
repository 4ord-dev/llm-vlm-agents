"""The show_interactive kill-switch and render-only-when-accepted rule."""

import json

from agent_project.consts import (
    STATUS_DENIED,
    STATUS_OK,
    TOOL_SHOW_INTERACTIVE,
    TOOL_SHOW_WIDGET,
)
from agent_project.interactive import interactive_request
from agent_project.policy import PolicyState
from agent_project.settings import load_settings
from agent_project.tools import execute_tool, specs_for

CODE = "from textual.widget import Widget\nclass W(Widget):\n    pass\n"


def _names(policy: PolicyState) -> set[str]:
    return {spec["function"]["name"] for spec in specs_for(policy)}


def test_switch_hides_and_denies_the_tool(store) -> None:
    off = PolicyState()
    assert TOOL_SHOW_INTERACTIVE in _names(PolicyState(allow_interactive=True))
    assert TOOL_SHOW_INTERACTIVE not in _names(off)
    assert TOOL_SHOW_WIDGET in _names(off)
    result = execute_tool(
        store,
        TOOL_SHOW_INTERACTIVE,
        {"title": "x", "code": CODE},
        policy=off,
    )
    assert result.status == STATUS_DENIED


def test_ui_renders_only_accepted_widgets() -> None:
    arguments = {"title": "T", "code": CODE}
    accepted = json.dumps({"status": STATUS_OK, "title": "T"})
    refused = json.dumps({"status": STATUS_DENIED, "message": "off"})
    assert interactive_request(arguments, accepted) == ("T", CODE)
    assert interactive_request(arguments, refused) is None
    assert interactive_request(arguments, "not json") is None
    assert interactive_request("{bad", accepted) is None


def test_setting_reads_env_and_defaults_off(tmp_path, monkeypatch) -> None:
    monkeypatch.delenv("ALLOW_INTERACTIVE", raising=False)
    assert not load_settings(tmp_path / "none.env", tmp_path).allow_interactive
    monkeypatch.setenv("ALLOW_INTERACTIVE", "on")
    assert load_settings(tmp_path / "none.env", tmp_path).allow_interactive
    monkeypatch.setenv("ALLOW_INTERACTIVE", "off")
    assert not load_settings(tmp_path / "none.env", tmp_path).allow_interactive
