# /// script
# requires-python = ">=3.11"
# dependencies = ["zeroconf>=0.132", "websockets>=13"]
# ///
"""Agentic companion: lets a desk agent on the same network send this machine a
notification or a message, after the owner paired them with a six-digit code.

Run:
  uv run companion/agentic_companion.py --name "Nikita's phone-sim" --simulate
  (Windows PowerShell: uv run .\\agentic_companion.py --name "..." --simulate)

Only whitelisted commands are accepted (ping, info, notify, show_text, and, when
you opt in, clipboard_get / clipboard_set and the skills you list in skills.toml).
There is no way to run arbitrary shell from the desk.

The pairing and signing code below mirrors agent_project/devices/protocol.py on
purpose: this file must run alone, with only zeroconf and websockets installed.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import hmac
import json
import os
import platform
import re
import secrets
import socket
import subprocess
import sys
import time
import tomllib
import uuid
from pathlib import Path
from typing import Any

VERSION = "1"
SERVICE_TYPE = "_agentic._tcp.local."
DEFAULT_PORT = 7788
CODE_DIGITS = 6
KEY_BYTES = 32
NONCE_BYTES = 16
REPLAY_WINDOW_S = 60.0
MAX_ATTEMPTS = 5
MAX_FRAME = 65_536
TITLE_MAX = 120
TEXT_MAX = 500
SKILL_TIMEOUT_S = 10
OUTPUT_MAX = 2000
HKDF_INFO = b"agentic-pair-v1"
PROOF_CLIENT = b"pair-client"
PROOF_SERVER = b"pair-server"
SIGNED_FIELDS = ("id", "ts", "nonce", "type", "body")
BASE_CAPS = ("ping", "info", "notify", "show_text")
CLIPBOARD_CAPS = ("clipboard_get", "clipboard_set")
SKILL_CAPS = ("list_skills", "run_skill")
NAME_PATTERN = re.compile(r"^[\w .'-]{1,60}$")
WINDOWS = "Windows"
DARWIN = "Darwin"
SKILLS_FILE = "skills.toml"
SKILLS_FILE_WINDOWS = "skills-windows.toml"
POWERSHELL = ["powershell", "-NoProfile", "-Command"]


def default_skills_path() -> Path:
    """The skills list that fits this OS, next to this file."""
    name = SKILLS_FILE_WINDOWS if platform.system() == WINDOWS else SKILLS_FILE
    return Path(__file__).with_name(name)


def clipboard_argv(write: bool) -> list[str]:
    """The command that reads or writes the clipboard on this OS."""
    system = platform.system()
    if system == DARWIN:
        return ["pbcopy"] if write else ["pbpaste"]
    if system == WINDOWS:
        return [*POWERSHELL, "$input | Set-Clipboard" if write else "Get-Clipboard"]
    return ["xclip", "-i"] if write else ["xclip", "-o"]


class ProtocolError(Exception):
    """A message that must be dropped."""


def derive_key(code: str, server_nonce: str, client_nonce: str) -> bytes:
    salt = bytes.fromhex(server_nonce) + bytes.fromhex(client_nonce)
    prk = hmac.new(salt, code.encode("utf-8"), hashlib.sha256).digest()
    return hmac.new(prk, HKDF_INFO + b"\x01", hashlib.sha256).digest()[:KEY_BYTES]


def pair_proof(key: bytes, role: bytes, server_nonce: str, client_nonce: str) -> str:
    material = role + bytes.fromhex(server_nonce) + bytes.fromhex(client_nonce)
    return hmac.new(key, material, hashlib.sha256).hexdigest()


def sign(key: bytes, message: dict[str, Any]) -> str:
    signed = {name: message.get(name) for name in SIGNED_FIELDS}
    raw = json.dumps(signed, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hmac.new(key, raw, hashlib.sha256).hexdigest()


def make_message(key: bytes, kind: str, body: dict[str, Any]) -> dict[str, Any]:
    message: dict[str, Any] = {
        "id": uuid.uuid4().hex,
        "ts": time.time(),
        "nonce": secrets.token_hex(NONCE_BYTES),
        "type": kind,
        "body": body,
    }
    message["mac"] = sign(key, message)
    return message


class NonceCache:
    def __init__(self) -> None:
        self._seen: dict[str, float] = {}

    def check(self, nonce: str, now: float) -> None:
        cutoff = now - REPLAY_WINDOW_S
        self._seen = {k: ts for k, ts in self._seen.items() if ts >= cutoff}
        if nonce in self._seen:
            raise ProtocolError("replayed message")
        self._seen[nonce] = now


def verify_message(
    key: bytes, message: dict[str, Any], cache: NonceCache, now: float | None = None
) -> dict[str, Any]:
    moment = time.time() if now is None else now
    mac = message.get("mac")
    if not isinstance(mac, str) or not hmac.compare_digest(mac, sign(key, message)):
        raise ProtocolError("bad MAC")
    stamp = message.get("ts")
    if not isinstance(stamp, int | float) or abs(moment - stamp) > REPLAY_WINDOW_S:
        raise ProtocolError("stale message")
    nonce = message.get("nonce")
    if not isinstance(nonce, str):
        raise ProtocolError("missing nonce")
    cache.check(nonce, moment)
    body = message.get("body")
    if not isinstance(body, dict):
        raise ProtocolError("malformed body")
    return body


def new_code() -> str:
    return "".join(secrets.choice("0123456789") for _ in range(CODE_DIGITS))


def banner(lines: list[str]) -> None:
    width = max(len(line) for line in lines) + 4
    print("+" + "-" * width + "+")
    for line in lines:
        print("|  " + line.ljust(width - 2) + "|")
    print("+" + "-" * width + "+", flush=True)


class Companion:
    """The device side: pairs with desks and answers whitelisted commands."""

    def __init__(
        self,
        name: str,
        state_dir: Path,
        *,
        code: str | None = None,
        simulate: bool = False,
        ask: bool = False,
        allow_clipboard: bool = False,
        skills_path: Path | None = None,
    ) -> None:
        self.name = name
        self.simulate = simulate
        self.ask = ask
        self.allow_clipboard = allow_clipboard
        self.code = code or new_code()
        self.failed_attempts = 0
        self.notifications: list[tuple[str, str]] = []
        self._state = state_dir / "pairs.json"
        self._cache = NonceCache()
        self._skills = self._load_skills(skills_path)
        self._pairs = self._load_pairs()

    # ---- state ------------------------------------------------------------

    def _load_pairs(self) -> dict[str, str]:
        try:
            loaded = json.loads(self._state.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return loaded if isinstance(loaded, dict) else {}

    def _save_pairs(self) -> None:
        self._state.parent.mkdir(parents=True, exist_ok=True)
        self._state.write_text(json.dumps(self._pairs), encoding="utf-8")
        os.chmod(self._state, 0o600)

    @staticmethod
    def _load_skills(path: Path | None) -> dict[str, dict[str, Any]]:
        if path is None or not path.is_file():
            return {}
        with path.open("rb") as handle:
            loaded = tomllib.load(handle)
        skills = loaded.get("skill", {})
        return {
            name: item
            for name, item in skills.items()
            if isinstance(item, dict) and isinstance(item.get("argv"), list)
        }

    def capabilities(self) -> list[str]:
        caps = list(BASE_CAPS)
        if self.allow_clipboard:
            caps += CLIPBOARD_CAPS
        if self._skills:
            caps += SKILL_CAPS
        return caps

    # ---- connection -------------------------------------------------------

    async def handle(self, socket_) -> None:
        """One websocket connection: hello, then pair or commands."""
        try:
            first = json.loads(await socket_.recv())
        except (ValueError, OSError):
            return
        desk_id = first.get("desk_id") if isinstance(first, dict) else None
        client_nonce = first.get("nonce") if isinstance(first, dict) else None
        if not isinstance(desk_id, str) or not _is_hex(client_nonce):
            return
        server_nonce = secrets.token_hex(NONCE_BYTES)
        known = desk_id in self._pairs
        if not known:
            banner([f"Pairing request for {self.name}", f"Code: {self.code}"])
        await socket_.send(
            json.dumps(
                {
                    "type": "hello",
                    "name": self.name,
                    "version": VERSION,
                    "caps": self.capabilities(),
                    "sim": self.simulate,
                    "nonce": server_nonce,
                    "paired": known,
                }
            )
        )
        async for raw in socket_:
            try:
                message = json.loads(raw)
            except ValueError:
                continue
            if not isinstance(message, dict):
                continue
            reply = await self._dispatch(message, desk_id, server_nonce, client_nonce)
            await socket_.send(json.dumps(reply))

    async def _dispatch(
        self,
        message: dict[str, Any],
        desk_id: str,
        server_nonce: str,
        client_nonce: str,
    ) -> dict[str, Any]:
        if message.get("type") == "pair":
            return self._pair(message, desk_id, server_nonce, client_nonce)
        if message.get("type") == "command":
            return await self._command(message, desk_id)
        return {"type": "error", "reason": "unknown message type"}

    def _pair(
        self,
        message: dict[str, Any],
        desk_id: str,
        server_nonce: str,
        client_nonce: str,
    ) -> dict[str, Any]:
        key = derive_key(self.code, server_nonce, client_nonce)
        expected = pair_proof(key, PROOF_CLIENT, server_nonce, client_nonce)
        proof = message.get("proof")
        if not isinstance(proof, str) or not hmac.compare_digest(proof, expected):
            self.failed_attempts += 1
            if self.failed_attempts >= MAX_ATTEMPTS:
                self.code, self.failed_attempts = new_code(), 0
                banner([f"Too many wrong codes. New code: {self.code}"])
            return {"type": "error", "reason": "The code was not accepted."}
        self._pairs[desk_id] = key.hex()
        self._save_pairs()
        self.failed_attempts = 0
        banner([f"Paired with a desk. {self.name} will now obey it."])
        return {
            "type": "paired",
            "proof": pair_proof(key, PROOF_SERVER, server_nonce, client_nonce),
        }

    async def _command(self, message: dict[str, Any], desk_id: str) -> dict[str, Any]:
        stored = self._pairs.get(desk_id)
        if stored is None:
            return {"type": "error", "reason": "This desk is not paired."}
        key = bytes.fromhex(stored)
        try:
            body = verify_message(key, message, self._cache)
        except ProtocolError as error:
            return {"type": "error", "reason": str(error)}
        command = body.get("command")
        args = body.get("args") if isinstance(body.get("args"), dict) else {}
        reply: dict[str, Any] = {"re": message["id"]}
        if command not in self.capabilities() and command not in ("ping", "info"):
            reply.update(ok=False, error=f"{command} is not available here.")
        elif self.ask and not await self._approved(str(command), args):
            reply.update(ok=False, error="The person at this device said no.")
        else:
            try:
                reply.update(ok=True, **await self._run(str(command), args))
            except (OSError, ValueError, subprocess.SubprocessError) as error:
                reply.update(ok=False, error=str(error))
        return make_message(key, "result", reply)

    async def _approved(self, command: str, args: dict[str, Any]) -> bool:
        prompt = f"Allow {command} {json.dumps(args)[:TEXT_MAX]}? [y/N] "
        answer = await asyncio.to_thread(input, prompt)
        return answer.strip().lower() in {"y", "yes"}

    # ---- commands ---------------------------------------------------------

    async def _run(self, command: str, args: dict[str, Any]) -> dict[str, Any]:
        text = str(args.get("text", ""))[:TEXT_MAX]
        if command == "ping":
            return {"pong": True}
        if command == "info":
            return {
                "name": self.name,
                "version": VERSION,
                "platform": platform.system(),
                "caps": self.capabilities(),
                "text": f"{self.name} is ready.",
            }
        if command == "notify":
            title = str(args.get("title", self.name))[:TITLE_MAX]
            await asyncio.to_thread(self.notify, title, text)
            return {"delivered": True}
        if command == "show_text":
            banner([f"Message for {self.name}:", text])
            return {"delivered": True}
        if command == "clipboard_get":
            return {"text": (await asyncio.to_thread(self._clipboard_get))[:TEXT_MAX]}
        if command == "clipboard_set":
            await asyncio.to_thread(self._clipboard_set, text)
            return {"delivered": True}
        if command == "list_skills":
            return {"skills": sorted(self._skills)}
        name = str(args.get("name", ""))
        if name not in self._skills:
            raise ValueError(f"No skill named {name}.")
        return await asyncio.to_thread(self._run_skill, name)

    def notify(self, title: str, text: str) -> None:
        self.notifications.append((title, text))
        if self.simulate:
            banner([f"[SIM] {title}", text])
            return
        system = platform.system()
        if system == "Darwin":
            script = [
                "osascript",
                "-e",
                "on run argv",
                "-e",
                "display notification (item 2 of argv) with title (item 1 of argv)",
                "-e",
                "end run",
                title,
                text,
            ]
        elif system == "Linux":
            script = ["notify-send", title, text]
        else:
            banner([title, text])
            return
        try:
            subprocess.run(script, check=True, timeout=SKILL_TIMEOUT_S)
        except (OSError, subprocess.SubprocessError):
            banner([title, text])

    def _clipboard_get(self) -> str:
        if not self.allow_clipboard:
            raise ValueError("The clipboard is disabled on this companion.")
        argv = clipboard_argv(write=False)
        done = subprocess.run(
            argv, capture_output=True, text=True, timeout=SKILL_TIMEOUT_S, check=True
        )
        return done.stdout

    def _clipboard_set(self, text: str) -> None:
        if not self.allow_clipboard:
            raise ValueError("The clipboard is disabled on this companion.")
        argv = clipboard_argv(write=True)
        subprocess.run(argv, input=text, text=True, timeout=SKILL_TIMEOUT_S, check=True)

    def _run_skill(self, name: str) -> dict[str, Any]:
        argv = [str(part) for part in self._skills[name]["argv"]]
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=SKILL_TIMEOUT_S,
            shell=False,
            check=False,
        )
        return {
            "exit": done.returncode,
            "output": (done.stdout + done.stderr)[:OUTPUT_MAX],
        }


def _is_hex(value: Any) -> bool:
    return isinstance(value, str) and bool(re.fullmatch(r"[0-9a-f]{2,128}", value))


def local_ip() -> str:
    probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        probe.connect(("10.255.255.255", 1))
        return probe.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        probe.close()


async def advertise(companion: Companion, port: int, address: str):
    """Publish `_agentic._tcp.local.` so desks can find this companion."""
    from zeroconf import ServiceInfo
    from zeroconf.asyncio import AsyncZeroconf

    label = re.sub(r"[^A-Za-z0-9 _-]", "", companion.name).strip() or "companion"
    info = ServiceInfo(
        SERVICE_TYPE,
        f"{label}.{SERVICE_TYPE}",
        addresses=[socket.inet_aton(address)],
        port=port,
        properties={
            "name": companion.name,
            "version": VERSION,
            "caps": ",".join(companion.capabilities()),
            "sim": "1" if companion.simulate else "0",
        },
    )
    zeroconf = AsyncZeroconf()
    await zeroconf.async_register_service(info)
    return zeroconf


async def run(args: argparse.Namespace) -> None:
    from websockets.asyncio.server import serve

    companion = Companion(
        args.name,
        Path(args.state_dir).expanduser(),
        code=args.code,
        simulate=args.simulate,
        ask=args.ask,
        allow_clipboard=args.allow_clipboard,
        skills_path=Path(args.skills) if args.skills else default_skills_path(),
    )
    async with serve(
        companion.handle, args.host, args.port, max_size=MAX_FRAME
    ) as server:
        port = server.sockets[0].getsockname()[1]
        address = args.advertise_ip or local_ip()
        zeroconf = (
            None if args.no_advertise else await advertise(companion, port, address)
        )
        banner(
            [
                f"{companion.name} listening on port {port}",
                f"Advertised address: {address}:{port}",
                f"Pairing code: {companion.code}",
                "Pair it from the desk app: Devices > Discover.",
            ]
        )
        try:
            await asyncio.Future()
        finally:
            if zeroconf is not None:
                await zeroconf.async_close()


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Agentic companion")
    parser.add_argument("--name", default=f"{platform.node()} companion")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--simulate", action="store_true", help="demo mode: SIM badge")
    parser.add_argument(
        "--ask", action="store_true", help="ask here before each command"
    )
    parser.add_argument("--allow-clipboard", action="store_true")
    parser.add_argument(
        "--skills", default=None, help="skills file (default: one that fits this OS)"
    )
    parser.add_argument(
        "--advertise-ip", default=None, help="address to advertise (default: detected)"
    )
    parser.add_argument("--state-dir", default="~/.agentic-companion")
    parser.add_argument("--code", default=None, help="fixed pairing code (testing)")
    parser.add_argument("--no-advertise", action="store_true")
    args = parser.parse_args(argv)
    if not NAME_PATTERN.fullmatch(args.name):
        parser.error("--name: letters, digits, spaces, . _ ' - only (max 60)")
    return args


if __name__ == "__main__":
    try:
        asyncio.run(run(parse_args()))
    except KeyboardInterrupt:
        sys.exit(0)
