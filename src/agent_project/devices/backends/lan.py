"""LAN backend: zeroconf discovery and a signed websocket conversation."""

from __future__ import annotations

import asyncio
import json
from typing import Any

from agent_project.devices import protocol
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import (
    ACCEPTED_VERSIONS,
    MANUAL_KEY_PREFIX,
    MAX_FRAME_BYTES,
    MSG_COMMAND,
    MSG_ERROR,
    MSG_HELLO,
    MSG_PAIR,
    MSG_PAIRED,
    MSG_RESULT,
    PROTOCOL_VERSION,
    REQUEST_TIMEOUT_S,
    SERVICE_TYPE,
)
from agent_project.devices.models import Device, Found

NOT_INSTALLED = "Install the devices extra: uv sync --extra devices"
UNREACHABLE = "The device is not reachable."
BAD_REPLY = "The device sent a reply that failed verification."


def available() -> bool:
    """True when zeroconf and websockets can be imported."""
    try:
        import websockets  # noqa: F401
        import zeroconf  # noqa: F401
    except ImportError:
        return False
    return True


def _txt(properties: dict[bytes, bytes | None], name: str) -> str:
    value = properties.get(name.encode("ascii"))
    return value.decode("utf-8", errors="replace") if value else ""


class LanBackend:
    """Talks to `agentic_companion.py` over the local network."""

    def __init__(self) -> None:
        if not available():
            raise BackendError(NOT_INSTALLED)

    async def discover(self, timeout_s: float) -> list[Found]:
        from zeroconf import ServiceStateChange
        from zeroconf.asyncio import AsyncServiceBrowser, AsyncZeroconf

        names: set[str] = set()

        def on_change(*, name: str, state_change: ServiceStateChange, **_rest) -> None:
            if state_change is not ServiceStateChange.Removed:
                names.add(name)

        async with AsyncZeroconf() as zc:
            browser = AsyncServiceBrowser(
                zc.zeroconf, SERVICE_TYPE, handlers=[on_change]
            )
            await asyncio.sleep(timeout_s)
            await browser.async_cancel()
            found = []
            for name in sorted(names):
                info = await zc.async_get_service_info(SERVICE_TYPE, name, 1500)
                item = self._found(name, info) if info else None
                if item is not None:
                    found.append(item)
        return found

    @staticmethod
    def _found(name: str, info: Any) -> Found | None:
        addresses = info.parsed_addresses()
        if not addresses:
            return None
        caps = tuple(part for part in _txt(info.properties, "caps").split(",") if part)
        return Found(
            key=name,
            name=_txt(info.properties, "name") or name.split(".")[0],
            address=f"{addresses[0]}:{info.port}",
            capabilities=caps,
            simulated=_txt(info.properties, "sim") == "1",
        )

    async def _open(self, device: Device, desk_id: str):
        socket, client_nonce, hello = await self._handshake(device.address, desk_id)
        return socket, client_nonce, hello["nonce"]

    async def _handshake(self, address: str, desk_id: str):
        from websockets.asyncio.client import connect

        try:
            socket = await asyncio.wait_for(
                connect(f"ws://{address}", max_size=MAX_FRAME_BYTES),
                REQUEST_TIMEOUT_S,
            )
        except (OSError, TimeoutError, ValueError) as error:
            raise BackendError(UNREACHABLE) from error
        client_nonce = protocol.new_nonce()
        await socket.send(
            json.dumps(
                {
                    "type": MSG_HELLO,
                    "version": PROTOCOL_VERSION,
                    "desk_id": desk_id,
                    "nonce": client_nonce,
                }
            )
        )
        hello = await self._receive(socket)
        version = str(hello.get("version", ""))
        if hello.get("type") != MSG_HELLO or not isinstance(hello.get("nonce"), str):
            await socket.close()
            raise BackendError(BAD_REPLY)
        if version not in ACCEPTED_VERSIONS:
            await socket.close()
            raise BackendError(BAD_REPLY)
        return socket, client_nonce, hello

    @staticmethod
    async def _receive(socket) -> dict[str, Any]:
        try:
            raw = await asyncio.wait_for(socket.recv(), REQUEST_TIMEOUT_S)
            loaded = json.loads(raw)
        except (OSError, TimeoutError, ValueError) as error:
            raise BackendError(UNREACHABLE) from error
        if not isinstance(loaded, dict):
            raise BackendError(BAD_REPLY)
        return loaded

    async def probe(self, address: str, desk_id: str) -> Found:
        """Connect to `host:port` and read the companion's hello."""
        socket, _client, hello = await self._handshake(address, desk_id)
        await socket.close()
        caps = hello.get("caps") if isinstance(hello.get("caps"), list) else []
        return Found(
            key=f"{MANUAL_KEY_PREFIX}{address}",
            name=str(hello.get("name") or address),
            address=address,
            capabilities=tuple(str(item) for item in caps),
            simulated=bool(hello.get("sim")),
        )

    async def pair(self, device: Device, code: str, desk_id: str) -> bytes:
        socket, client_nonce, server_nonce = await self._open(device, desk_id)
        try:
            key = protocol.derive_key(code, server_nonce, client_nonce)
            proof = protocol.pair_proof(
                key, protocol.PROOF_CLIENT, server_nonce, client_nonce
            )
            await socket.send(json.dumps({"type": MSG_PAIR, "proof": proof}))
            reply = await self._receive(socket)
            if reply.get("type") == MSG_ERROR:
                raise BackendError(str(reply.get("reason", "Pairing refused.")))
            expected = protocol.pair_proof(
                key, protocol.PROOF_SERVER, server_nonce, client_nonce
            )
            if reply.get("type") != MSG_PAIRED or reply.get("proof") != expected:
                raise BackendError(BAD_REPLY)
            return key
        finally:
            await socket.close()

    async def request(
        self,
        device: Device,
        key: bytes,
        desk_id: str,
        command: str,
        args: dict[str, str],
    ) -> dict[str, Any]:
        socket, _client_nonce, _server_nonce = await self._open(device, desk_id)
        try:
            message = protocol.make_message(
                key, MSG_COMMAND, {"command": command, "args": args}
            )
            await socket.send(json.dumps(message))
            reply = await self._receive(socket)
            if reply.get("type") == MSG_ERROR:
                raise BackendError(str(reply.get("reason", "The device refused.")))
            try:
                body = protocol.verify_message(key, reply, protocol.NonceCache())
            except protocol.ProtocolError as error:
                raise BackendError(BAD_REPLY) from error
            if reply.get("type") != MSG_RESULT or body.get("re") != message["id"]:
                raise BackendError(BAD_REPLY)
            if not body.get("ok", False):
                raise BackendError(str(body.get("error", "The device refused.")))
            return {k: v for k, v in body.items() if k not in {"re", "ok"}}
        finally:
            await socket.close()

    async def close(self) -> None:
        return None
