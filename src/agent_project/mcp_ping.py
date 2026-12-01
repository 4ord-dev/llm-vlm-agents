"""Tiny stdio MCP server used to prove the agent can call another server."""

from mcp.server import MCPServer

PING_TEXT = "pong-from-mcp"


def make_ping_server() -> MCPServer:
    """One tool, no mounts, so a client can check the MCP round trip."""
    server = MCPServer("ping")

    def ping() -> str:
        """Return a fixed word so a caller can prove this server answered."""
        return PING_TEXT

    server.add_tool(ping, name="ping")
    return server


def main() -> None:
    make_ping_server().run("stdio")


if __name__ == "__main__":
    main()
