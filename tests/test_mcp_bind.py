"""Desk MCP listens on loopback and the router address, never on every interface."""

import socket

from agent_project.consts import MCP_FORBIDDEN_BIND_HOSTS, MCP_HTTP_HOST
from agent_project.mcp_server import bind_listeners
from agent_project.mcp_service import desk_client_urls, listen_addresses, router_ipv4


def test_listen_addresses_never_use_every_interface() -> None:
    addresses = listen_addresses("0.0.0.0")
    assert MCP_HTTP_HOST in addresses
    assert "::1" in addresses
    assert "0.0.0.0" not in addresses
    assert "::" not in addresses

    with_lan = listen_addresses("10.100.5.1")
    assert with_lan[-1] == "10.100.5.1"
    assert "0.0.0.0" not in with_lan


def test_router_ipv4_is_a_single_host() -> None:
    address = router_ipv4()
    if address is None:
        return
    assert address not in MCP_FORBIDDEN_BIND_HOSTS
    assert address != MCP_HTTP_HOST
    socket.inet_aton(address)


def test_listeners_accept_loopback_and_skip_every_interface() -> None:
    hosts = listen_addresses("0.0.0.0")
    sockets = bind_listeners(hosts, 0)
    try:
        bound = {sock.getsockname()[0] for sock in sockets}
        assert MCP_HTTP_HOST in bound
        assert "0.0.0.0" not in bound
        assert "::" not in bound
        port = sockets[0].getsockname()[1]
        with socket.create_connection((MCP_HTTP_HOST, port), timeout=1):
            pass
    finally:
        for sock in sockets:
            sock.close()


def test_client_urls_include_localhost_and_router_ip() -> None:
    urls = desk_client_urls()
    assert "http://127.0.0.1:8765/mcp" in urls
    assert "http://localhost:8765/mcp" in urls
    lan = router_ipv4()
    if lan is not None:
        assert f"http://{lan}:8765/mcp" in urls
    assert all("0.0.0.0" not in url for url in urls)
