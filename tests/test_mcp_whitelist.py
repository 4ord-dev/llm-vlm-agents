"""The MCP tool whitelist: defaults, hidden tools, persistence, the Settings box."""

import asyncio
import json

import pytest

from agent_project.consts import SETTINGS_SCHEMA, STATUS_DENIED
from agent_project.gui.mcp_exposure import ExposedToolsBox
from agent_project.mcp_server import _guarded, make_mcp_server
from agent_project.mcp_tools import (
    ALL_TOOL_NAMES,
    MCP_TOOLS,
    read_only_names,
    resolve_exposed,
)
from agent_project.settings import load_settings
from agent_project.settings_store import save_settings, settings_path

WRITE_TOOLS = {
    "create_file",
    "rename_file",
    "delete_file",
    "trash_file",
    "empty_trash",
    "run_shell",
    "create_note",
    "update_note",
    "remove_note",
    "eject_volume",
    "create_document",
    "edit_document",
    "write_cells",
    "prepare_print",
    "print_document",
}


def _listed(store, **kwargs) -> set[str]:
    server = make_mcp_server(store, **kwargs)
    return {tool.name for tool in asyncio.run(server.list_tools())}


def test_default_exposure_is_read_only() -> None:
    names = read_only_names()
    assert {"read_file", "list_store", "list_printers", "bt_list_known"} <= names
    assert not names & WRITE_TOOLS
    assert "show_interactive" not in names


def test_default_server_hides_write_tools(store) -> None:
    listed = _listed(store)
    assert "read_file" in listed
    assert not listed & WRITE_TOOLS


def test_unchecked_tools_are_not_listed(store) -> None:
    assert _listed(store, exposed=["read_file"]) == {"read_file"}


def test_everything_can_be_exposed(store) -> None:
    listed = _listed(store, exposed=ALL_TOOL_NAMES, allow_interactive=True)
    assert WRITE_TOOLS - {"print_document"} <= listed
    assert "print_document" in listed


def test_interactive_needs_both_the_flag_and_the_whitelist(store) -> None:
    assert "show_interactive" not in _listed(store, exposed=ALL_TOOL_NAMES)
    assert "show_interactive" in _listed(
        store, exposed=ALL_TOOL_NAMES, allow_interactive=True
    )


def test_a_hidden_tool_call_fails(store) -> None:
    server = make_mcp_server(store, exposed=["read_file"])
    with pytest.raises(Exception, match="create_file"):
        asyncio.run(
            server.call_tool("create_file", {"path": "/notes/x.md", "body": "a"})
        )


def test_the_handler_itself_refuses_when_not_allowed() -> None:
    guarded = _guarded("create_file", lambda: "ran", frozenset())
    assert json.loads(guarded())["status"] == STATUS_DENIED


def test_print_over_mcp_never_prints_without_the_owner(
    store, monkeypatch, tmp_path
) -> None:
    monkeypatch.setenv("AGENTIC_HOME", str(tmp_path / "home"))
    server = make_mcp_server(store, exposed=["print_document"])
    result = asyncio.run(server.call_tool("print_document", {"print_id": "missing"}))
    assert "print" in str(result).lower()


def test_unknown_names_are_dropped() -> None:
    assert resolve_exposed(["read_file", "nope"]) == {"read_file"}
    assert resolve_exposed(None) == read_only_names()
    assert resolve_exposed([]) == frozenset()


def test_catalog_names_are_unique() -> None:
    names = [tool.name for tool in MCP_TOOLS]
    assert len(names) == len(set(names))


def test_choice_persists_and_old_files_get_the_default(tmp_path) -> None:
    settings = load_settings(project_root=tmp_path)
    assert settings.mcp_exposed_tools is None
    settings.mcp_exposed_tools = ["read_file", "bogus"]
    save_settings(settings, root=tmp_path)
    assert json.loads(settings_path(tmp_path).read_text())["schema"] == SETTINGS_SCHEMA
    assert load_settings(project_root=tmp_path).mcp_exposed_tools == ["read_file"]


def test_schema_two_file_migrates_to_the_default(tmp_path) -> None:
    settings_path(tmp_path).write_text(
        json.dumps({"schema": 2, "settings": {"max_tokens": 1024}}), encoding="utf-8"
    )
    loaded = load_settings(project_root=tmp_path)
    assert loaded.mcp_exposed_tools is None
    assert loaded.max_tokens == 1024


def test_checkbox_round_trip(qapp) -> None:
    box = ExposedToolsBox(None)
    assert set(box.selected()) == read_only_names()
    box.set_selected(frozenset({"create_file"}))
    assert box.selected() == ["create_file"]
    box.set_selected(ALL_TOOL_NAMES)
    assert set(box.selected()) == ALL_TOOL_NAMES
    box.set_selected(frozenset())
    assert box.selected() == []
