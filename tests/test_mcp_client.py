import json
import sys

import pytest

from agent_project.consts import (
    STATUS_OK,
    TOOL_CALL_MCP_TOOL,
    TOOL_DESK_MCP_STATUS,
    TOOL_LIST_MCP_TOOLS,
    TOOL_SET_DESK_MCP,
)
from agent_project.mcp_client import clear_stdio_servers, register_stdio_server
from agent_project.mcp_ping import PING_TEXT
from agent_project.mcp_service import DeskMcpService, install_service
from agent_project.tools import execute_tool


def _payload(observation) -> dict:
    return json.loads(observation.text)


@pytest.mark.slow
def test_agent_calls_a_running_mcp_server(yes_gate, store) -> None:
    register_stdio_server(
        "ping",
        sys.executable,
        ["-m", "agent_project.mcp_ping"],
    )
    try:
        listed = execute_tool(store, TOOL_LIST_MCP_TOOLS, {"server": "ping"})
        body = _payload(listed)
        assert body["status"] == STATUS_OK
        assert any(item["name"] == "ping" for item in body["tools"])

        called = execute_tool(
            store,
            TOOL_CALL_MCP_TOOL,
            {"server": "ping", "tool": "ping", "arguments_json": "{}"},
            gate=yes_gate,
        )
        assert _payload(called)["status"] == STATUS_OK
        assert PING_TEXT in called.text
    finally:
        clear_stdio_servers()


def test_agent_can_start_and_stop_desk_mcp(yes_gate, store) -> None:
    service = DeskMcpService(
        command=[sys.executable, "-c", "import time; time.sleep(30)"],
        ready=lambda: True,
    )
    install_service(service)
    try:
        idle = execute_tool(store, TOOL_DESK_MCP_STATUS, {})
        assert _payload(idle)["enabled"] is False

        started = execute_tool(
            store, TOOL_SET_DESK_MCP, {"enabled": True}, gate=yes_gate
        )
        assert _payload(started)["enabled"] is True
        assert service.running()

        stopped = execute_tool(
            store, TOOL_SET_DESK_MCP, {"enabled": False}, gate=yes_gate
        )
        assert _payload(stopped)["enabled"] is False
        assert not service.running()
    finally:
        service.stop()
