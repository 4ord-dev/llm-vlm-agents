"""Which tools our MCP server may expose: the catalog, groups and defaults."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass

GROUP_FILES = "Files"
GROUP_NOTES = "Notes"
GROUP_TIME = "Time"
GROUP_WIDGETS = "Widgets"
GROUP_DEVICES = "Devices"
GROUP_PORTS = "Ports"
GROUP_BLUETOOTH = "Bluetooth"
GROUP_PRINT = "Print"
GROUP_DOCUMENTS = "Documents"
GROUPS = (
    GROUP_FILES,
    GROUP_NOTES,
    GROUP_TIME,
    GROUP_WIDGETS,
    GROUP_DEVICES,
    GROUP_PORTS,
    GROUP_BLUETOOTH,
    GROUP_PRINT,
    GROUP_DOCUMENTS,
)


@dataclass(frozen=True)
class McpTool:
    """One tool the server can expose; read-only ones are on by default."""

    name: str
    group: str
    read_only: bool


def _tools(group: str, read: tuple[str, ...], write: tuple[str, ...]) -> list[McpTool]:
    return [McpTool(name, group, True) for name in read] + [
        McpTool(name, group, False) for name in write
    ]


MCP_TOOLS: tuple[McpTool, ...] = tuple(
    [
        *_tools(
            GROUP_FILES,
            ("list_store", "search_store", "read_file", "list_trash"),
            (
                "create_file",
                "rename_file",
                "delete_file",
                "trash_file",
                "empty_trash",
                "run_shell",
            ),
        ),
        *_tools(
            GROUP_NOTES,
            ("list_notes", "read_note"),
            ("create_note", "update_note", "remove_note"),
        ),
        *_tools(GROUP_TIME, ("read_clock", "read_calendar"), ()),
        *_tools(
            GROUP_WIDGETS, ("show_widget",), ("show_interactive", "interactive_engine")
        ),
        *_tools(GROUP_DEVICES, ("list_devices",), ()),
        *_tools(
            GROUP_PORTS,
            (
                "list_port_devices",
                "describe_port_device",
                "list_displays",
                "list_network_interfaces",
            ),
            ("eject_volume",),
        ),
        *_tools(GROUP_BLUETOOTH, ("bt_list_known",), ()),
        *_tools(GROUP_PRINT, ("list_printers",), ("prepare_print", "print_document")),
        *_tools(
            GROUP_DOCUMENTS,
            ("read_document", "read_sheet"),
            (
                "create_document",
                "edit_document",
                "create_spreadsheet",
                "write_cells",
                "add_sheet",
                "export_pdf",
            ),
        ),
    ]
)
ALL_TOOL_NAMES = frozenset(tool.name for tool in MCP_TOOLS)


def read_only_names() -> frozenset[str]:
    """The read-only preset, which is also the default."""
    return frozenset(tool.name for tool in MCP_TOOLS if tool.read_only)


def resolve_exposed(stored: Iterable[str] | None) -> frozenset[str]:
    """The tools to expose: the stored choice without unknown names, or the default."""
    if stored is None:
        return read_only_names()
    return frozenset(stored) & ALL_TOOL_NAMES
