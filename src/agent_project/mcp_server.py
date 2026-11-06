"""Local MCP server (JSON-RPC over stdio). Same functions as the agent."""

from mcp.server import MCPServer

from agent_project.confirm import ConfirmationGate
from agent_project.consts import DEFAULT_MOUNT_VIRTUAL
from agent_project.mounts import Store, default_store
from agent_project.note_drawer import (
    create_note,
    list_notes,
    read_note,
    remove_note,
    update_note,
)
from agent_project.store_tools import list_store, read_file, search_store
from agent_project.time_tools import read_calendar, read_clock
from agent_project.write_tools import add_note, delete_file


def make_mcp_server(
    store: Store | None = None,
    gate: ConfirmationGate | None = None,
) -> MCPServer:
    """Build a stdio MCP server that calls the agent tool functions."""
    mounted = store or default_store()
    confirm = gate or ConfirmationGate()
    server = MCPServer("desk-assistant")

    def list_store_tool(path: str = DEFAULT_MOUNT_VIRTUAL) -> str:
        """Read-only: list files under a virtual store path such as /data."""
        return list_store(mounted, path).text

    def search_store_tool(query: str) -> str:
        """Read-only: search mounted notes and files by name or text."""
        return search_store(mounted, query).text

    def read_file_tool(path: str) -> str:
        """Read-only: read a text file by virtual path."""
        return read_file(mounted, path).text

    def add_note_tool(name: str, body: str) -> str:
        """Reversible write: create /data/notes/<name>.md if missing."""
        return add_note(mounted, name, body).text

    def delete_file_tool(path: str) -> str:
        """Sensitive: delete a mounted file after a real Python grant."""
        return delete_file(mounted, path, confirm).text

    def read_clock_tool() -> str:
        """Read-only: local date, time, timezone, ISO stamps, unix time."""
        return read_clock().text

    def read_calendar_tool(year: int | None = None, month: int | None = None) -> str:
        """Read-only: month calendar grid. Defaults to the local month."""
        return read_calendar(year, month).text

    def list_notes_tool(kind: str = "") -> str:
        """List notes in the /notes drawer. Optional kind filter."""
        return list_notes(mounted, kind).text

    def read_note_tool(path: str) -> str:
        """Read one /notes drawer note by virtual path."""
        return read_note(mounted, path).text

    def create_note_tool(
        kind: str,
        name: str = "",
        label: str = "",
        body: str = "",
        items: list[str] | None = None,
    ) -> str:
        """Create a /notes drawer note (quick, labeled, datetime, checklist, other)."""
        return create_note(
            mounted,
            kind,
            name=name,
            label=label,
            body=body,
            items=items,
        ).text

    def update_note_tool(
        path: str,
        label: str = "",
        body: str = "",
        items: list[str] | None = None,
    ) -> str:
        """Change label or body of an existing /notes drawer note."""
        return update_note(
            mounted, path, label=label, body=body, items=items
        ).text

    def remove_note_tool(path: str) -> str:
        """Sensitive: delete a /notes drawer note after a real Python grant."""
        return remove_note(mounted, path, confirm).text

    server.add_tool(list_store_tool, name="list_store")
    server.add_tool(search_store_tool, name="search_store")
    server.add_tool(read_file_tool, name="read_file")
    server.add_tool(add_note_tool, name="add_note")
    server.add_tool(delete_file_tool, name="delete_file")
    server.add_tool(read_clock_tool, name="read_clock")
    server.add_tool(read_calendar_tool, name="read_calendar")
    server.add_tool(list_notes_tool, name="list_notes")
    server.add_tool(read_note_tool, name="read_note")
    server.add_tool(create_note_tool, name="create_note")
    server.add_tool(update_note_tool, name="update_note")
    server.add_tool(remove_note_tool, name="remove_note")
    return server


def main() -> None:
    make_mcp_server().run("stdio")


if __name__ == "__main__":
    main()
