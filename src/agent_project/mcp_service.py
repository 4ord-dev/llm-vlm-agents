"""Start and stop the local desk MCP server. The model cannot pick the command."""

import atexit
import socket
import subprocess
import sys
import threading
import time
from collections.abc import Callable

from agent_project.consts import (
    MCP_FORBIDDEN_BIND_HOSTS,
    MCP_HTTP_HOST,
    MCP_HTTP_PATH,
    MCP_HTTP_PORT,
    MCP_IPV6_LOOPBACK,
    MCP_LOCALHOST_NAME,
    MCP_ROUTE_PROBE_HOST,
    MCP_ROUTE_PROBE_PORT,
    MCP_START_POLL_SECONDS,
    MCP_START_WAIT_SECONDS,
    STATUS_INVALID,
    STATUS_OK,
)
from agent_project.results import ToolObservation, observation


class DeskMcpService:
    """Own one localhost HTTP process that speaks MCP."""

    def __init__(
        self,
        command: list[str] | None = None,
        port: int = MCP_HTTP_PORT,
        ready: Callable[[], bool] | None = None,
    ) -> None:
        self._command = command or [
            sys.executable,
            "-m",
            "agent_project",
            "--mcp-http",
        ]
        self._port = port
        self._ready = ready
        self._process: subprocess.Popen[bytes] | None = None
        self._lock = threading.Lock()

    def running(self) -> bool:
        with self._lock:
            return self._alive()

    def start(self) -> tuple[bool, str]:
        """Spawn the server and wait until the port accepts a connection."""
        with self._lock:
            if self._alive():
                return True, "Desk MCP server is already running."
            try:
                self._process = subprocess.Popen(
                    self._command,
                    stdin=subprocess.DEVNULL,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
            except OSError:
                self._process = None
                return False, "Desk MCP server did not start."
            if self._wait_until_up():
                return True, "Desk MCP server is running."
            self._stop_locked()
            return False, "Desk MCP server did not start."

    def stop(self) -> tuple[bool, str]:
        with self._lock:
            if not self._alive():
                self._process = None
                return True, "Desk MCP server is off."
            self._stop_locked()
            return True, "Desk MCP server is off."

    def _alive(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def _wait_until_up(self) -> bool:
        if self._ready is not None:
            return self._alive() and self._ready()
        deadline = time.perf_counter() + MCP_START_WAIT_SECONDS
        while time.perf_counter() < deadline:
            if not self._alive():
                return False
            try:
                with socket.create_connection(
                    (MCP_HTTP_HOST, self._port),
                    timeout=MCP_START_POLL_SECONDS,
                ):
                    return True
            except OSError:
                time.sleep(MCP_START_POLL_SECONDS)
        return False

    def _stop_locked(self) -> None:
        process = self._process
        self._process = None
        if process is None or process.poll() is not None:
            return
        process.terminate()
        try:
            process.wait(timeout=MCP_START_WAIT_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=MCP_START_WAIT_SECONDS)


_service: DeskMcpService | None = None


def router_ipv4() -> str | None:
    """IPv4 of the interface the router uses. No packet is sent."""
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect((MCP_ROUTE_PROBE_HOST, MCP_ROUTE_PROBE_PORT))
        address = probe.getsockname()[0]
    except OSError:
        return None
    finally:
        probe.close()
    if address in MCP_FORBIDDEN_BIND_HOSTS or address == MCP_HTTP_HOST:
        return None
    return address


def listen_addresses(lan_ip: str | None = None) -> list[str]:
    """Loopback addresses plus the router IPv4. Never every interface."""
    if lan_ip is None:
        lan_ip = router_ipv4()
    addresses = [MCP_HTTP_HOST, MCP_IPV6_LOOPBACK]
    if lan_ip and lan_ip not in MCP_FORBIDDEN_BIND_HOSTS and lan_ip not in addresses:
        addresses.append(lan_ip)
    return [item for item in addresses if item not in MCP_FORBIDDEN_BIND_HOSTS]


def desk_client_urls() -> list[str]:
    """URLs a client on this machine or the LAN may call while the server is on."""
    names = [MCP_HTTP_HOST, MCP_LOCALHOST_NAME]
    lan_ip = router_ipv4()
    if lan_ip and lan_ip not in names:
        names.append(lan_ip)
    return [f"http://{name}:{MCP_HTTP_PORT}{MCP_HTTP_PATH}" for name in names]


def desk_endpoint() -> str:
    """Streamable HTTP address the agent itself uses."""
    return f"http://{MCP_HTTP_HOST}:{MCP_HTTP_PORT}{MCP_HTTP_PATH}"


def desk_service() -> DeskMcpService:
    """The process Settings and the agent tools share."""
    global _service
    if _service is None:
        _service = DeskMcpService()
    return _service


def install_service(service: DeskMcpService) -> None:
    """Tests replace the shared service. The previous process is stopped."""
    global _service
    if _service is not None and _service is not service:
        _service.stop()
    _service = service


def desk_mcp_status() -> ToolObservation:
    running = desk_service().running()
    message = "Desk MCP server is running." if running else "Desk MCP server is off."
    return observation(STATUS_OK, message, enabled=running)


def set_desk_mcp(enabled: bool) -> ToolObservation:
    service = desk_service()
    ok, message = service.start() if enabled else service.stop()
    if not ok:
        return observation(STATUS_INVALID, message, enabled=False)
    return observation(STATUS_OK, message, enabled=service.running())


def _stop_on_exit() -> None:
    if _service is not None:
        _service.stop()


atexit.register(_stop_on_exit)
