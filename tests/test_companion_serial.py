"""Serial allow-list on the companion. No real port is opened."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
import time
import types
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
DESK = "desk-serial"
KEY = b"k" * 32

DESCRIBE = {
    "name": "desk-clock",
    "protocol": 1,
    "baud": 115200,
    "commands": [
        {
            "name": "get_time",
            "args": [],
            "description": "Read the clock chip.",
        },
        {
            "name": "set_time",
            "args": [
                {
                    "name": "datetime",
                    "type": "string",
                    "pattern": (
                        "^20[0-9]{2}-[0-9]{2}-[0-9]{2}"
                        "T[0-9]{2}:[0-9]{2}:[0-9]{2}$"
                    ),
                    "required": True,
                }
            ],
            "description": "Set the clock chip.",
        },
        {
            "name": "show",
            "args": [
                {
                    "name": "text",
                    "type": "string",
                    "pattern": "^[0-9_-]{1,4}$",
                    "required": True,
                },
                {
                    "name": "seconds",
                    "type": "int",
                    "min": 1,
                    "max": 3600,
                    "default": 5,
                },
            ],
            "description": "Show up to 4 characters.",
        },
        {
            "name": "countdown",
            "args": [
                {
                    "name": "minutes",
                    "type": "int",
                    "min": 1,
                    "max": 99,
                    "required": True,
                }
            ],
            "description": "Count down.",
        },
        {
            "name": "brightness",
            "args": [
                {
                    "name": "level",
                    "type": "int",
                    "min": 1,
                    "max": 8,
                    "required": True,
                }
            ],
            "description": "Brightness.",
        },
        {
            "name": "mode",
            "args": [
                {
                    "name": "mode",
                    "type": "enum",
                    "values": ["clock"],
                    "required": True,
                }
            ],
            "description": "Return to the clock.",
        },
    ],
}


def _load():
    spec = importlib.util.spec_from_file_location(
        "companion_serial_under_test", ROOT / "companion" / "agentic_companion.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["companion_serial_under_test"] = module
    spec.loader.exec_module(module)
    return module


companion = _load()


class SerialFailure(Exception):
    """Stand-in for serial.SerialException."""


class IdleTimer:
    """Records idle-close timers so tests never wait 60 seconds."""

    pending: list[IdleTimer] = []

    def __init__(self, interval, function, args=None, kwargs=None):
        self.interval = interval
        self.function = function
        self.args = args or ()
        self.kwargs = kwargs or {}
        self.daemon = True
        self.cancelled = False
        IdleTimer.pending.append(self)

    def start(self) -> None:
        return None

    def cancel(self) -> None:
        self.cancelled = True


class PortInfo:
    def __init__(self, device: str, vid: int | None, pid: int | None, description: str):
        self.device = device
        self.vid = vid
        self.pid = pid
        self.description = description


class FakeSerial:
    opened: list[FakeSerial] = []
    fail_writes = 0
    mode = "ok"

    def __init__(self, port, baudrate=115200, timeout=0.1, write_timeout=1):
        time.sleep(companion.PORT_RESET_S)
        self.port = port
        self.is_open = True
        self.writes: list[bytes] = []
        self._in = bytearray()
        FakeSerial.opened.append(self)

    def reset_input_buffer(self) -> None:
        self._in.clear()

    def write(self, data: bytes) -> int:
        if FakeSerial.fail_writes:
            FakeSerial.fail_writes -= 1
            raise SerialFailure("disconnected")
        payload = bytes(data)
        self.writes.append(payload)
        self._in.extend(self._answer(payload))
        return len(payload)

    def read(self, size: int = 1) -> bytes:
        if not self._in:
            return b""
        take = min(size, len(self._in))
        out = bytes(self._in[:take])
        del self._in[:take]
        return out

    @property
    def in_waiting(self) -> int:
        return len(self._in)

    def close(self) -> None:
        self.is_open = False

    def _answer(self, data: bytes) -> bytes:
        if FakeSerial.mode == "bad":
            return b"not-json\n"
        if FakeSerial.mode == "huge":
            return b"{" + b"x" * (companion.PORT_TEXT_MAX + 8) + b"\n"
        if data == b"?\n":
            return (json.dumps(DESCRIBE) + "\n").encode("utf-8")
        if data.startswith(b"? "):
            if FakeSerial.mode == "v1":
                return b'{"ok": false, "error": "unknown"}\n'
            name = data.decode("utf-8").strip()[2:]
            page = {"name": name, "man": "timer length in minutes, 1-99, e.g. 25"}
            return (json.dumps(page) + "\n").encode("utf-8")
        text = data.decode("utf-8").strip()
        if text == "get_time":
            body = {"ok": True, "time": "2026-12-12T18:30:05", "valid": True}
            return (json.dumps(body) + "\n").encode("utf-8")
        if text.split(" ", 1)[0] in {"show", "countdown", "set_time", "mode"}:
            return b'{"ok": true}\n'
        return b'{"ok": false, "error": "unknown"}\n'


def _install(monkeypatch, ports: list[PortInfo]) -> None:
    FakeSerial.opened = []
    FakeSerial.fail_writes = 0
    FakeSerial.mode = "ok"
    IdleTimer.pending = []
    serial_mod = types.ModuleType("serial")
    serial_mod.Serial = FakeSerial
    serial_mod.SerialException = SerialFailure
    tools = types.ModuleType("serial.tools")
    listing = types.ModuleType("serial.tools.list_ports")
    listing.comports = lambda: ports
    serial_mod.tools = tools
    tools.list_ports = listing
    monkeypatch.setitem(sys.modules, "serial", serial_mod)
    monkeypatch.setitem(sys.modules, "serial.tools", tools)
    monkeypatch.setitem(sys.modules, "serial.tools.list_ports", listing)
    monkeypatch.setattr(companion.time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(time, "sleep", lambda _seconds: None)
    monkeypatch.setattr(companion.threading, "Timer", IdleTimer)


def _ports() -> list[PortInfo]:
    return [
        PortInfo("COM3", 0x2341, 0x0043, "Arduino Uno"),
        PortInfo("COM4", 0x2A03, 0x0043, "Arduino"),
        PortInfo("COM5", 0x1A86, 0x7523, "USB Serial"),
        PortInfo("COM6", 0x10C4, 0xEA60, "CP210x"),
        PortInfo("COM7", 0x0403, 0x6001, "FTDI"),
        PortInfo("COM8", 0x1234, 0x0001, "Other"),
        PortInfo("COM9", None, None, "No vid"),
    ]


def _config(body: str) -> dict:
    return companion.load_config(body)


def _hub(tmp_path: Path, body: str) -> companion.SerialHub:
    state = tmp_path / "state"
    state.mkdir()
    return companion.SerialHub(state, _config(body))


def _allow_com3() -> str:
    return (
        "[tools]\nallow = ["
        '"list_tools", "list_ports", "describe_port", "port_call"]\n'
        "[[ports.allow]]\nport = 'COM3'\n"
    )


def _companion(tmp_path: Path, body: str):
    state = tmp_path / "state"
    state.mkdir()
    device = companion.Companion(
        "PC",
        state,
        code="424242",
        simulate=True,
        config=_config(body),
    )
    device._pairs[DESK] = KEY.hex()
    return device


async def _command(device, name: str, args: dict):
    message = companion.make_message(
        KEY, "command", {"command": name, "args": args}
    )
    return await device._command(message, DESK)


def test_detect_ports_guesses_boards(monkeypatch) -> None:
    _install(monkeypatch, _ports())
    found = {item["port"]: item for item in companion.detect_ports()}
    assert found["COM3"]["vid_pid"] == "2341:0043"
    assert found["COM3"]["board_guess"] == "Arduino"
    assert found["COM4"]["board_guess"] == "Arduino"
    assert found["COM5"]["board_guess"] == "CH340 (Arduino clone)"
    assert found["COM6"]["board_guess"] == "CP210x"
    assert found["COM7"]["board_guess"] == "FTDI"
    assert found["COM8"]["board_guess"] == ""
    assert found["COM9"]["vid_pid"] == ""


def test_denied_by_default_and_by_tools_allow(tmp_path: Path, monkeypatch) -> None:
    _install(monkeypatch, _ports())
    empty = {"ports": []}
    info = {"port": "COM3", "vid_pid": "2341:0043"}
    assert companion.SerialHub.allowed(empty, info) is None
    body = (
        '[tools]\nallow = ["ping", "list_tools"]\n'
        "[[ports.allow]]\nport = 'COM3'\n"
    )
    device = _companion(tmp_path, body)
    assert "list_ports" not in device.capabilities()
    refused = asyncio.run(_command(device, "list_ports", {}))
    assert refused["code"] == "denied"
    assert "Traceback" not in refused["reason"]
    tools = asyncio.run(_command(device, "list_tools", {}))
    names = [item["name"] for item in tools["body"]["tools"]]
    assert "list_ports" not in names
    assert "port_call" not in names
    hub = device.hub
    with pytest.raises(companion.PathDenied, match="not allowed"):
        hub.describe("COM4")
    seen = hub.list_allowed()
    assert [row["port"] for row in seen["ports"]] == ["COM3"]
    assert seen["ports"][0]["name"] == ""
    assert seen["ports"][0]["commands"] == []


def test_describe_parses_caches_and_rejects_bad_replies(
    tmp_path: Path, monkeypatch
) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    found = hub.describe("COM3")
    assert found["name"] == "desk-clock"
    assert any(item["name"] == "show" for item in found["commands"])
    cache = tmp_path / "state" / "ports-cache.json"
    stored = json.loads(cache.read_text(encoding="utf-8"))
    assert stored["COM3"]["name"] == "desk-clock"
    hub.describe("COM3")
    assert len(FakeSerial.opened) == 1
    hub.describe("COM3", refresh=True)
    assert len(FakeSerial.opened) == 1
    assert FakeSerial.opened[0].writes.count(b"?\n") == 2
    listed = hub.list_allowed()["ports"][0]
    assert listed["name"] == "desk-clock"
    assert "get_time" in listed["commands"]
    FakeSerial.mode = "bad"
    with pytest.raises(companion.PortError, match="JSON"):
        hub.describe("COM3", refresh=True)
    FakeSerial.mode = "huge"
    with pytest.raises(companion.PortError, match="too large"):
        hub.describe("COM3", refresh=True)


def test_handle_opens_once_and_commands_build_the_line(
    tmp_path: Path, monkeypatch
) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    hub.call("COM3", "show", {"text": "_"})
    hub.call("COM3", "countdown", {"minutes": 1})
    hub.call("COM3", "set_time", {"datetime": "2026-12-12T18:30:05"})
    assert len(FakeSerial.opened) == 1
    writes = FakeSerial.opened[0].writes
    assert writes[0] == b"?\n"
    assert b"show _ 5\n" in writes
    assert b"countdown 1\n" in writes
    assert b"set_time 2026-12-12T18:30:05\n" in writes


def test_bad_args_are_rejected_before_any_write(tmp_path: Path, monkeypatch) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    hub.call("COM3", "get_time", {})
    before = list(FakeSerial.opened[0].writes)
    with pytest.raises(companion.ParamRejected):
        hub.call("COM3", "countdown", {"minutes": 100})
    with pytest.raises(companion.ParamRejected):
        hub.call("COM3", "show", {"text": "HI"})
    with pytest.raises(companion.ParamRejected):
        hub.call("COM3", "set_time", {"datetime": "nope"})
    with pytest.raises(companion.ParamRejected):
        hub.call("COM3", "show", {"text": "1 2"})
    assert FakeSerial.opened[0].writes == before


def test_command_outside_the_entry_is_denied(tmp_path: Path, monkeypatch) -> None:
    _install(monkeypatch, _ports())
    body = _allow_com3().replace(
        "port = 'COM3'\n", "port = 'COM3'\ncommands = ['get_time']\n"
    )
    hub = _hub(tmp_path, body)
    hub.call("COM3", "get_time", {})
    before = list(FakeSerial.opened[0].writes)
    with pytest.raises(companion.PathDenied, match="not allowed"):
        hub.call("COM3", "show", {"text": "_"})
    assert FakeSerial.opened[0].writes == before


def test_retry_after_serial_exception(tmp_path: Path, monkeypatch) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    hub.describe("COM3")
    FakeSerial.fail_writes = 1
    parsed = hub.call("COM3", "get_time", {})
    assert parsed["time"] == "2026-12-12T18:30:05"
    assert len(FakeSerial.opened) == 2
    assert FakeSerial.opened[0].is_open is False
    assert b"get_time\n" in FakeSerial.opened[1].writes


def test_config_round_trip_and_both_keys_refused() -> None:
    body = "\n".join(
        [
            "[ports]",
            "idle_close_s = 30",
            "[[ports.allow]]",
            "port = 'COM3'",
            'commands = ["get_time", "show"]',
            "[[ports.allow]]",
            'vid_pid = "2A03:0043"',
            "[tools]",
            'allow = ["list_ports", "describe_port", "port_call"]',
        ]
    )
    loaded = companion.load_config(body + "\n")
    assert loaded["idle_close_s"] == 30
    assert loaded["ports"][1]["vid_pid"] == "2a03:0043"
    assert companion.load_config(companion.dump_config(loaded)) == loaded
    both = "[[ports.allow]]\nport = 'COM3'\nvid_pid = '2341:0043'\n"
    with pytest.raises(companion.ConfigError, match="exactly one"):
        companion.load_config(both)


def test_ensure_copy_joins_an_existing_file_write_tool(tmp_path: Path) -> None:
    path = tmp_path / "companion.toml"
    path.write_text("[tools]\nallow = ['write_file', 'delete']\n", encoding="utf-8")
    companion.ensure_copy(path)
    allow = list(companion.load_config(path.read_text(encoding="utf-8"))["allow"])
    assert allow[allow.index("delete") + 1] == "copy"
    companion.ensure_copy(path)
    again = list(companion.load_config(path.read_text(encoding="utf-8"))["allow"])
    assert again.count("copy") == 1
    plain = tmp_path / "read.toml"
    plain.write_text("[tools]\nallow = ['list_dir', 'read_file']\n", encoding="utf-8")
    companion.ensure_copy(plain)
    quiet = list(companion.load_config(plain.read_text(encoding="utf-8"))["allow"])
    assert "copy" not in quiet


def test_ensure_port_man_joins_the_other_serial_tools(tmp_path: Path) -> None:
    path = tmp_path / "companion.toml"
    path.write_text(_allow_com3(), encoding="utf-8")
    companion.ensure_port_man(path)
    allow = list(companion.load_config(path.read_text(encoding="utf-8"))["allow"])
    assert allow[allow.index("port_call") + 1] == "port_man"
    companion.ensure_port_man(path)
    again = list(companion.load_config(path.read_text(encoding="utf-8"))["allow"])
    assert again.count("port_man") == 1


def test_man_timeout_uses_the_cached_description(
    tmp_path: Path, monkeypatch
) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    hub.describe("COM3")
    calls = {"n": 0}

    def fail(self, port: str, payload: bytes, timeout_s: float) -> dict:
        del self, port, payload, timeout_s
        calls["n"] += 1
        raise companion.PortError("The device did not answer in time.")

    monkeypatch.setattr(companion.SerialHub, "_send_locked", fail)
    page = hub.man("COM3", "countdown")
    assert "man_unsupported" in page["man"]
    assert "minutes: int" in page["man"]
    assert "required" in page["man"]
    assert "1-99" in page["man"]
    assert "not_found" not in page["man"]
    assert hub.man("COM3", "countdown")["man"] == page["man"]
    assert calls["n"] == 1


def test_config_issues_warns_when_port_call_is_missing() -> None:
    body = "[[ports.allow]]\nport = 'COM3'\n[tools]\nallow = [\"ping\"]\n"
    issues = companion.config_issues(body)
    assert any("port_call" in item for item in issues)


def test_idle_timer_closes_the_handle(tmp_path: Path, monkeypatch) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    hub.describe("COM3")
    timer = IdleTimer.pending[-1]
    assert timer.interval == companion.IDLE_CLOSE_S
    assert timer.cancelled is False
    timer.function(*timer.args)
    assert FakeSerial.opened[0].is_open is False


def test_signed_describe_returns_the_name(tmp_path: Path, monkeypatch) -> None:
    _install(monkeypatch, _ports())
    device = _companion(tmp_path, _allow_com3())
    reply = asyncio.run(_command(device, "describe_port", {"port": "COM3"}))
    assert reply["type"] == "result"
    assert reply["body"]["ok"] is True
    assert reply["body"]["name"] == "desk-clock"
    missing = asyncio.run(_command(device, "describe_port", {"port": "COM9"}))
    assert missing["code"] == "denied"
    assert "Traceback" not in missing["reason"]
    listed = asyncio.run(_command(device, "list_tools", {}))
    names = [item["name"] for item in listed["body"]["tools"]]
    assert names.count("list_ports") == 1
    assert "describe_port" in names and "port_call" in names


def test_man_caches_and_a_v1_device_has_no_manual(
    tmp_path: Path, monkeypatch
) -> None:
    _install(monkeypatch, _ports())
    hub = _hub(tmp_path, _allow_com3())
    first = hub.man("COM3", "countdown")
    assert first["man"] == "timer length in minutes, 1-99, e.g. 25"
    writes = FakeSerial.opened[0].writes
    assert writes.count(b"?\n") == 1
    assert writes.count(b"? countdown\n") == 1
    second = hub.man("COM3", "countdown")
    assert second == first
    assert writes.count(b"? countdown\n") == 1
    stored = json.loads((tmp_path / "state" / "ports-cache.json").read_text())
    assert stored["COM3"]["man_pages"]["countdown"] == first["man"]
    FakeSerial.mode = "v1"
    before = len(writes)
    missing = hub.man("COM3", "brightness")
    assert "man_unsupported" in missing["man"]
    assert "level: int" in missing["man"]
    assert "1-8" in missing["man"]
    assert "not_found" not in missing["man"]
    again = hub.man("COM3", "brightness")
    assert again["man"] == missing["man"]
    assert len(writes) == before + 1
