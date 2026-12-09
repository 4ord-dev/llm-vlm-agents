"""MCP catalog: add, change, remove, and check. Env servers stay locked."""

import asyncio
import json
import sys

import pytest
from textual.widgets import Input, OptionList, Static, TabbedContent

from agent_project.consts import (
    STATUS_INVALID,
    STATUS_OK,
    TOOL_ADD_MCP_SERVER,
    TOOL_CHECK_MCP_SERVER,
    TOOL_REMOVE_MCP_SERVER,
    TOOL_UPDATE_MCP_SERVER,
)
from agent_project.mcp_catalog import use_catalog
from agent_project.mcp_client import clear_stdio_servers
from agent_project.tools import execute_tool
from agent_project.tui import DeskApp


def _payload(observation) -> dict:
    return json.loads(observation.text)


def test_agent_adds_checks_renames_and_removes_a_server(
    yes_gate, store, tmp_path, monkeypatch
):
    monkeypatch.delenv("MCP_SERVERS", raising=False)
    use_catalog(tmp_path / "mcp-servers.json")
    clear_stdio_servers()
    try:
        added = execute_tool(
            store,
            TOOL_ADD_MCP_SERVER,
            {
                "name": "ping",
                "transport": "stdio",
                "command": sys.executable,
                "args_json": '["-m", "agent_project.mcp_ping"]',
            },
            gate=yes_gate,
        )
        assert _payload(added)["status"] == STATUS_OK

        checked = execute_tool(store, TOOL_CHECK_MCP_SERVER, {"name": "ping"})
        body = _payload(checked)
        assert body["status"] == STATUS_OK
        assert body["up"] is True
        assert "ping" in body["tools"]

        renamed = execute_tool(
            store,
            TOOL_UPDATE_MCP_SERVER,
            {"name": "ping", "new_name": "pong"},
            gate=yes_gate,
        )
        assert _payload(renamed)["status"] == STATUS_OK

        removed = execute_tool(
            store, TOOL_REMOVE_MCP_SERVER, {"name": "pong"}, gate=yes_gate
        )
        assert _payload(removed)["status"] == STATUS_OK

        missing = execute_tool(store, TOOL_CHECK_MCP_SERVER, {"name": "pong"})
        assert _payload(missing)["up"] is False
    finally:
        clear_stdio_servers()
        use_catalog(None)


def test_env_server_stays_locked(yes_gate, store, tmp_path, monkeypatch):
    monkeypatch.setenv(
        "MCP_SERVERS",
        json.dumps([{"name": "fixed", "command": sys.executable, "args": []}]),
    )
    use_catalog(tmp_path / "mcp-servers.json")
    try:
        removed = execute_tool(
            store, TOOL_REMOVE_MCP_SERVER, {"name": "fixed"}, gate=yes_gate
        )
        body = _payload(removed)
        assert body["status"] == STATUS_INVALID
        assert "cannot be changed" in body["message"]
    finally:
        use_catalog(None)


def test_every_interface_url_is_rejected(yes_gate, store, tmp_path, monkeypatch):
    monkeypatch.delenv("MCP_SERVERS", raising=False)
    use_catalog(tmp_path / "mcp-servers.json")
    try:
        added = execute_tool(
            store,
            TOOL_ADD_MCP_SERVER,
            {
                "name": "wide",
                "transport": "http",
                "url": "http://0.0.0.0:8765/mcp",
            },
            gate=yes_gate,
        )
        body = _payload(added)
        assert body["status"] == STATUS_INVALID
        assert "one host" in body["message"]
    finally:
        use_catalog(None)


@pytest.mark.slow
def test_settings_mcp_tab_adds_and_checks(tmp_path) -> None:
    app = DeskApp(chats_root=tmp_path)

    async def scenario() -> None:
        async with app.run_test(size=(100, 36)) as pilot:
            await pilot.pause()
            app.action_settings()
            await pilot.pause()
            screen = app.screen
            screen.query_one("#settings-tabs", TabbedContent).active = "settings-mcp"
            await pilot.pause()
            screen.query_one("#mcp-name", Input).value = "ping"
            screen.query_one("#mcp-command", Input).value = sys.executable
            screen.query_one(
                "#mcp-args", Input
            ).value = '["-m", "agent_project.mcp_ping"]'
            await pilot.click("#mcp-add")
            await pilot.pause()
            listing = screen.query_one("#mcp-server-list", OptionList)
            assert listing.get_option("ping").id == "ping"
            await pilot.click("#mcp-check")
            result = ""
            for _ in range(40):
                await pilot.pause(0.25)
                result = str(screen.query_one("#mcp-check-result", Static).render())
                if "is up" in result:
                    break
            assert "is up" in result
            assert "ping" in result
            await pilot.click("#mcp-remove")
            await pilot.pause()
            assert listing.option_count == 0
            await pilot.press("escape")
            await pilot.pause()
            assert len(app.screen_stack) == 1

    asyncio.run(scenario())
