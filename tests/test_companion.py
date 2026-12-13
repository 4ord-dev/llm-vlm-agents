"""The companion and the LAN backend over a real websocket on 127.0.0.1."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest
from websockets.asyncio.client import connect
from websockets.asyncio.server import serve

from agent_project.devices import protocol
from agent_project.devices.backends.base import BackendError
from agent_project.devices.backends.lan import LanBackend
from agent_project.devices.models import Device

ROOT = Path(__file__).resolve().parent.parent
CODE = "424242"
DESK = "desk-test"
ONE_BYTE = 1


def _load_companion():
    spec = importlib.util.spec_from_file_location(
        "agentic_companion", ROOT / "companion" / "agentic_companion.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["agentic_companion"] = module
    spec.loader.exec_module(module)
    return module


companion_module = _load_companion()


def _companion(tmp_path: Path, **options):
    skills = tmp_path / "skills.toml"
    skills.write_text('[skill.hello]\nargv = ["echo", "hi"]\n')
    return companion_module.Companion(
        "Test phone-sim",
        tmp_path / "state",
        code=CODE,
        simulate=True,
        skills_path=skills,
        **options,
    )


def _device(port: int) -> Device:
    return Device(
        id="dev-1", key="k", name="Test phone-sim", address=f"127.0.0.1:{port}"
    )


def _serve(companion, scenario):
    async def main():
        async with serve(companion.handle, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            return await scenario(port)

    return asyncio.run(main())


def test_both_protocol_implementations_agree() -> None:
    sn, cn = "aa" * 16, "bb" * 16
    key = protocol.derive_key(CODE, sn, cn)
    assert companion_module.derive_key(CODE, sn, cn) == key
    message = {"id": "1", "ts": 1.0, "nonce": "n", "type": "command", "body": {"a": 1}}
    assert companion_module.sign(key, message) == protocol.sign(key, message)


def test_pair_then_notify_and_skills(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        backend, device = LanBackend(), _device(port)
        with pytest.raises(BackendError, match="not accepted"):
            await backend.pair(device, "000000", DESK)
        key = await backend.pair(device, CODE, DESK)
        args = {"title": "Agentic", "text": "Demo starts now"}
        sent = await backend.request(device, key, DESK, "notify", args)
        skills = await backend.request(device, key, DESK, "list_skills", {})
        ran = await backend.request(device, key, DESK, "run_skill", {"name": "hello"})
        return sent, skills, ran

    sent, skills, ran = _serve(companion, scenario)
    assert sent == {"delivered": True}
    assert skills == {"skills": ["hello"]}
    assert ran["exit"] == 0 and "hi" in ran["output"]
    assert companion.notifications == [("Agentic", "Demo starts now")]


def test_unpaired_desk_and_unknown_or_disabled_commands_are_refused(
    tmp_path: Path,
) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        backend, device = LanBackend(), _device(port)
        with pytest.raises(BackendError, match="not paired"):
            await backend.request(device, b"k" * 32, DESK, "ping", {})
        key = await backend.pair(device, CODE, DESK)
        with pytest.raises(BackendError, match="not available"):
            await backend.request(device, key, DESK, "clipboard_get", {})
        with pytest.raises(BackendError, match="not available"):
            await backend.request(device, key, DESK, "rm -rf /", {})
        with pytest.raises(BackendError, match="No skill"):
            await backend.request(device, key, DESK, "run_skill", {"name": "evil"})

    _serve(companion, scenario)


async def _handshake(port: int):
    socket = await connect(f"ws://127.0.0.1:{port}")
    client_nonce = protocol.new_nonce()
    await socket.send(
        json.dumps(
            {"type": "hello", "desk_id": DESK, "desk": DESK, "nonce": client_nonce}
        )
    )
    hello = json.loads(await socket.recv())
    return socket, client_nonce, hello["nonce"]


def test_tampered_mac_is_rejected(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        key = await LanBackend().pair(_device(port), CODE, DESK)
        socket, _cn, _sn = await _handshake(port)
        message = protocol.make_message(
            key, "command", {"command": "notify", "args": {"text": "hi"}}
        )
        message["body"]["args"]["text"] = "tampered"
        await socket.send(json.dumps(message))
        reply = json.loads(await socket.recv())
        await socket.close()
        return reply

    reply = _serve(companion, scenario)
    assert reply["type"] == "error" and "MAC" in reply["reason"]
    assert companion.notifications == []


def test_replayed_message_is_rejected(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        key = await LanBackend().pair(_device(port), CODE, DESK)
        message = protocol.make_message(
            key, "command", {"command": "notify", "args": {"text": "once"}}
        )
        replies = []
        for _ in range(2):
            socket, _cn, _sn = await _handshake(port)
            await socket.send(json.dumps(message))
            replies.append(json.loads(await socket.recv()))
            await socket.close()
        return replies

    first, second = _serve(companion, scenario)
    assert first["type"] == "result"
    assert second["type"] == "error" and "replayed" in second["reason"]
    assert len(companion.notifications) == 1


def test_stale_message_is_rejected(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        key = await LanBackend().pair(_device(port), CODE, DESK)
        old = protocol.make_message(
            key, "command", {"command": "ping", "args": {}}, now=1.0
        )
        socket, _cn, _sn = await _handshake(port)
        await socket.send(json.dumps(old))
        reply = json.loads(await socket.recv())
        await socket.close()
        return reply

    assert "stale" in _serve(companion, scenario)["reason"]


def test_five_wrong_codes_rotate_the_code(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        backend, device = LanBackend(), _device(port)
        for _ in range(5):
            with pytest.raises(BackendError):
                await backend.pair(device, "111111", DESK)

    _serve(companion, scenario)
    assert companion.code != CODE


def test_pairing_survives_a_restart(tmp_path: Path) -> None:
    first = _companion(tmp_path)

    async def pair(port: int):
        return await LanBackend().pair(_device(port), CODE, DESK)

    key = _serve(first, pair)
    second = _companion(tmp_path)

    async def send(port: int):
        return await LanBackend().request(_device(port), key, DESK, "ping", {})

    reply = _serve(second, send)
    assert reply["pong"] is True
    assert isinstance(reply.get("tools_hash"), str) and reply["tools_hash"]


def _serve_in_thread(companion):
    """Serve on a thread's own loop; returns (port, stop)."""
    import threading

    loop = asyncio.new_event_loop()
    ready = threading.Event()
    box: dict = {}

    async def start() -> None:
        server = await serve(companion.handle, "127.0.0.1", 0)
        box["port"] = server.sockets[0].getsockname()[1]
        ready.set()

    def run() -> None:
        loop.create_task(start())
        loop.run_forever()

    threading.Thread(target=run, daemon=True).start()
    ready.wait(5)
    return box["port"], lambda: loop.call_soon_threadsafe(loop.stop)


def test_hub_with_the_lan_backend_over_a_thread_loop(
    tmp_path: Path, monkeypatch
) -> None:
    from agent_project import keychain
    from agent_project.devices.hub import DeviceHub
    from agent_project.devices.models import Found

    monkeypatch.setattr(keychain, "_backend", lambda: None)
    companion = _companion(tmp_path)
    port, stop = _serve_in_thread(companion)
    hub = DeviceHub(LanBackend(), tmp_path / "devices.json")
    try:
        found = Found("k", "Test phone-sim", f"127.0.0.1:{port}", ("notify",), True)
        hub._merge(found)
        hub.pair("dev-1", CODE)
        hub.send("dev-1", "notify", {"title": "T", "text": "hello"})
        assert companion.notifications == [("T", "hello")]
        assert hub.device("dev-1").simulated
    finally:
        hub.close()
        stop()


def test_windows_clipboard_uses_powershell(monkeypatch) -> None:
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")
    assert companion_module.clipboard_argv(write=False)[-1] == "Get-Clipboard"
    assert companion_module.clipboard_argv(write=True)[-1] == "$input | Set-Clipboard"
    assert companion_module.clipboard_argv(write=True)[0] == "powershell"


def test_unix_clipboard_commands_are_unchanged(monkeypatch) -> None:
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Darwin")
    assert companion_module.clipboard_argv(write=False) == ["pbpaste"]
    assert companion_module.clipboard_argv(write=True) == ["pbcopy"]
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Linux")
    assert companion_module.clipboard_argv(write=True) == ["xclip", "-i"]


def test_default_skills_file_follows_the_system(monkeypatch) -> None:
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")
    assert companion_module.default_skills_path().name == "skills-windows.toml"
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Darwin")
    assert companion_module.default_skills_path().name == "skills.toml"
    import tomllib

    windows = ROOT / "companion" / "skills-windows.toml"
    skills = tomllib.loads(windows.read_text(encoding="utf-8"))["skill"]
    assert skills["say-hello"]["argv"][:2] == ["cmd", "/c"]


def test_notify_argv_keeps_quotes_and_substitutions_out_of_the_script() -> None:
    nasty = 'say "hi" $(rm -rf /)'
    windows, env = companion_module.notify_argv("Windows", "Title", nasty)
    assert nasty not in " ".join(windows)
    assert env[companion_module.NOTIFY_TEXT_ENV] == nasty
    assert windows[:5] == [
        "powershell",
        "-NoProfile",
        "-WindowStyle",
        "Hidden",
        "-Command",
    ]
    mac, mac_env = companion_module.notify_argv("Darwin", "Title", nasty)
    assert mac[0] == "osascript" and nasty in mac and mac_env == {}
    linux, linux_env = companion_module.notify_argv("Linux", "Title", nasty)
    assert linux == ["notify-send", "Title", nasty]
    assert linux_env == {}


def test_notify_falls_back_to_the_banner_when_notify_fails(
    tmp_path, monkeypatch, capsys
):
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")

    def boom(*_args, **_kwargs):
        raise OSError("powershell missing")

    monkeypatch.setattr(companion_module.subprocess, "run", boom)
    companion = _companion(tmp_path)
    companion.simulate = False
    companion.notify("Title", "Body")
    captured = capsys.readouterr()
    assert "Body" in captured.out
    assert "notify failed" in captured.err


def test_show_text_notifies_and_still_prints(tmp_path, monkeypatch, capsys) -> None:
    companion = _companion(tmp_path)
    seen: list[tuple[str, str]] = []
    monkeypatch.setattr(
        companion, "notify", lambda title, text: seen.append((title, text))
    )
    sent = asyncio.run(companion._run("show_text", {"text": "hello"}))
    assert sent == {"delivered": True}
    assert seen == [(f"Message for {companion.name}", "hello")]
    assert "hello" in capsys.readouterr().out


def test_advertise_ip_option_is_parsed() -> None:
    args = companion_module.parse_args(["--advertise-ip", "192.168.1.9"])
    assert args.advertise_ip == "192.168.1.9"
    assert companion_module.parse_args([]).skills is None


def _space(home: Path, *, virtual: bool = False, mount: tuple[str, str] | None = None):
    text = ["[paths]", f"virtual = {str(virtual).lower()}"]
    if mount is not None:
        name, real = mount
        text += ["[[paths.mount]]", f'name = "{name}"', f'real = "{real}"']
    config = companion_module.load_config("\n".join(text) + "\n")
    return companion_module.PathSpace(config, home=home)


def test_home_mode_maps_a_virtual_path(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    (home / "x").write_text("hi", encoding="utf-8")
    space = _space(home)
    assert space.list_paths() == [{"path": "/home", "kind": "dir", "read_only": False}]
    assert space.resolve("/home/x") == (home / "x").resolve()
    assert space.read_file("/home/x") == "hi"


def test_read_bytes_returns_an_image_and_refuses_a_huge_one(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    payload = b"\x89PNG\r\n\x1a\npx"
    (home / "shot.png").write_bytes(payload)
    space = _space(home)
    assert space.read_bytes("/home/shot.png") == payload
    huge = home / "big.png"
    huge.write_bytes(payload)
    with huge.open("ab") as handle:
        handle.truncate(companion_module.IMAGE_READ_MAX + ONE_BYTE)
    with pytest.raises(companion_module.PathDenied):
        space.read_bytes("/home/big.png")


def test_dotdot_and_a_symlink_cannot_leave_the_mount(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    outside = tmp_path / "secret.txt"
    outside.write_text("no", encoding="utf-8")
    (home / "link").symlink_to(outside)
    space = _space(home)
    with pytest.raises(companion_module.PathDenied):
        space.resolve("/home/../secret.txt")
    with pytest.raises(companion_module.PathDenied):
        space.resolve("/home/link")


def test_the_deny_list_blocks_a_matching_component(tmp_path: Path) -> None:
    home = tmp_path / "home"
    (home / ".ssh").mkdir(parents=True)
    (home / ".ssh" / "id").write_text("key", encoding="utf-8")
    space = _space(home)
    with pytest.raises(companion_module.PathDenied):
        space.resolve("/home/.ssh/id")


def test_virtual_without_mounts_hides_every_path(tmp_path: Path) -> None:
    space = _space(tmp_path, virtual=True)
    assert space.list_paths() == []
    assert companion_module.path_mode_of(space.config) == "none"
    with pytest.raises(companion_module.PathDenied):
        space.resolve("/home/x")


def test_virtual_mode_keeps_only_declared_mounts(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    space = _space(tmp_path, virtual=True, mount=("docs", str(docs)))
    assert space.list_paths() == [{"path": "/docs", "kind": "dir", "read_only": False}]
    assert companion_module.path_mode_of(space.config) == "virtual"
    with pytest.raises(companion_module.PathDenied):
        space.resolve("/home")


def test_reserved_mount_names_and_old_keys_are_refused(tmp_path: Path) -> None:
    for name in ("home", "device", "port", "bluetooth"):
        text = (
            "[paths]\nvirtual = true\n[[paths.mount]]\n"
            f'name = "{name}"\nreal = "{tmp_path}"\n'
        )
        with pytest.raises(companion_module.ConfigError, match="reserved"):
            companion_module.load_config(text)
    with pytest.raises(companion_module.ConfigError, match="virtual = true"):
        companion_module.load_config(
            "[paths]\nvirtual = false\n[[paths.mount]]\n"
            f'name = "docs"\nreal = "{tmp_path}"\n'
        )
    with pytest.raises(companion_module.ConfigError, match="were removed"):
        companion_module.load_config('[paths]\nmode = "home"\n')
    loaded = companion_module.load_config(
        "[paths]\nvirtual = true\n[[paths.mount]]\n"
        f'name = "docs"\nreal = "{tmp_path}"\nread_only = true\n'
    )
    assert loaded["mounts"][0]["read_only"] is True


def test_an_unknown_config_key_is_refused() -> None:
    with pytest.raises(companion_module.ConfigError, match="nope"):
        companion_module.load_config("[nope]\nvalue = 1\n")


def test_a_local_tool_param_must_match_its_regex() -> None:
    argv = ["echo", "hello {who}"]
    params = {"who": "^[A-Za-z ]{1,30}$"}
    with pytest.raises(companion_module.ParamRejected):
        companion_module.bind_argv(argv, params, {"who": "x; rm"})
    assert companion_module.bind_argv(argv, params, {"who": "Ada"}) == [
        "echo",
        "hello Ada",
    ]


def test_listing_and_reading_stop_at_the_limits(tmp_path: Path) -> None:
    home = tmp_path / "home"
    home.mkdir()
    for index in range(companion_module.LIST_DIR_MAX + 1):
        (home / f"f{index}").write_text("x", encoding="utf-8")
    space = _space(home)
    assert len(space.list_dir("/home")) == companion_module.LIST_DIR_MAX
    blob = b"a" * (companion_module.READ_FILE_MAX + 8)
    (home / "big").write_bytes(blob)
    got = space.read_file("/home/big")
    assert len(got.encode("utf-8")) == companion_module.READ_FILE_MAX
    (home / "bin").write_bytes(b"a\x00b")
    with pytest.raises(companion_module.PathDenied):
        space.read_file("/home/bin")


def test_print_config_example_is_valid_and_commented() -> None:
    example = companion_module.CONFIG_EXAMPLE
    assert "virtual = false" in example
    loaded = companion_module.load_config(example)
    assert loaded["virtual"] is False
    assert "list_dir" in loaded["allow"]


def test_probe_reads_the_hello_of_a_companion_at_an_address(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    async def scenario(port: int):
        return await LanBackend().probe(f"127.0.0.1:{port}", DESK), port

    found, port = _serve(companion, scenario)
    assert found.name == "Test phone-sim"
    assert found.address == f"127.0.0.1:{port}"
    assert found.simulated is True
    assert "notify" in found.capabilities


def _with_config(tmp_path: Path, body: str, **options):
    home = tmp_path / "home"
    home.mkdir(parents=True, exist_ok=True)
    return companion_module.Companion(
        "Test phone-sim",
        tmp_path / "state",
        code=CODE,
        simulate=True,
        config=companion_module.load_config(body),
        home=home,
        **options,
    ), home


def test_commands_follow_the_allow_list_and_hello_caps_match(tmp_path: Path) -> None:
    allow = ["ping", "info", "list_tools", "list_paths", "list_dir", "read_file"]
    body = (
        "[paths]\nvirtual = false\n[tools]\nallow = ["
        + ", ".join(f'"{name}"' for name in allow)
        + "]\n"
    )
    companion, home = _with_config(tmp_path, body)
    (home / "note.txt").write_text("hello", encoding="utf-8")

    async def scenario(port: int):
        backend, device = LanBackend(), _device(port)
        found = await backend.probe(device.address, DESK)
        key = await backend.pair(device, CODE, DESK)
        socket, _cn, _sn = await _handshake(port)
        denied = protocol.make_message(
            key, "command", {"command": "notify", "args": {"text": "no"}}
        )
        await socket.send(json.dumps(denied))
        refused = json.loads(await socket.recv())
        await socket.close()
        listed = await backend.request(device, key, DESK, "list_dir", {"path": "/home"})
        read = await backend.request(
            device, key, DESK, "read_file", {"path": "/home/note.txt"}
        )
        info = await backend.request(device, key, DESK, "info", {})
        return found, refused, listed, read, info

    found, refused, listed, read, info = _serve(companion, scenario)
    assert list(found.capabilities) == allow
    assert refused["code"] == "denied"
    assert "note.txt" in listed["entries"]
    assert read["text"] == "hello"
    assert info["path_mode"] == "home" and info["version"] == "2"
    assert str(Path.home()) not in json.dumps(info)


def test_an_empty_virtual_tree_denies_paths_and_keeps_tools(tmp_path: Path) -> None:
    body = """
[paths]
virtual = true
[tools]
allow = ["ping", "list_tools", "list_paths", "list_dir"]
"""
    companion, _home = _with_config(tmp_path, body)
    source = (ROOT / "companion" / "agentic_companion.py").read_text(encoding="utf-8")
    assert "PROVIDER_CHILDREN" not in source
    assert "system_profiler" not in source

    async def scenario(port: int):
        backend, device = LanBackend(), _device(port)
        key = await backend.pair(device, CODE, DESK)
        listed = await backend.request(device, key, DESK, "list_paths", {})
        tools = await backend.request(device, key, DESK, "list_tools", {})
        socket, _cn, _sn = await _handshake(port)
        message = protocol.make_message(
            key, "command", {"command": "list_dir", "args": {"path": "/home"}}
        )
        await socket.send(json.dumps(message))
        refused = json.loads(await socket.recv())
        await socket.close()
        return listed, tools, refused

    listed, tools, refused = _serve(companion, scenario)
    assert listed == {"mode": "none", "paths": []}
    assert any(item["name"] == "list_tools" for item in tools["tools"])
    assert refused["code"] == "denied"
    assert refused["reason"] == "No paths are available."


def test_file_commands_write_move_and_delete(tmp_path: Path) -> None:
    docs = tmp_path / "docs"
    docs.mkdir()
    locked = tmp_path / "locked"
    locked.mkdir()
    body = (
        "[paths]\nvirtual = true\n"
        '[[paths.mount]]\nname = "docs"\n'
        f'real = "{docs}"\n'
        '[[paths.mount]]\nname = "locked"\n'
        f'real = "{locked}"\nread_only = true\n'
        "[tools]\nallow = ["
        '"write_file", "mkdir", "move", "delete", "read_file" ]\n'
    )
    home_body = (
        "[paths]\nvirtual = false\n[tools]\nallow = ["
        '"write_file", "mkdir", "move", "delete" ]\n'
    )
    companion, home = _with_config(tmp_path, home_body)
    assert companion._write_file({"path": "/home/a.txt", "text": "hi"})["bytes"] == 2
    with pytest.raises(companion_module.PathDenied, match="File exists"):
        companion._write_file({"path": "/home/a.txt", "text": "no"})
    companion._write_file({"path": "/home/a.txt", "text": "ok", "overwrite": True})
    assert (home / "a.txt").read_text(encoding="utf-8") == "ok"
    companion._mkdir("/home/box")
    (home / "box" / "keep").write_text("x", encoding="utf-8")
    with pytest.raises(companion_module.PathDenied, match="not empty"):
        companion._delete("/home/box")
    (home / "box" / "keep").unlink()
    companion._delete("/home/box")
    with pytest.raises(companion_module.PathDenied, match="mount root"):
        companion._delete("/home")
    companion._write_file({"path": "/home/b.txt", "text": "b"})
    companion._move("/home/b.txt", "/home/c.txt")
    with pytest.raises(companion_module.PathDenied, match="already exists"):
        companion._move("/home/a.txt", "/home/c.txt")
    companion._copy("/home/c.txt", "/home/d.txt")
    assert (home / "d.txt").read_text(encoding="utf-8") == "b"
    (home / "src").mkdir()
    (home / "src" / "a.txt").write_text("a", encoding="utf-8")
    companion._copy("/home/src", "/home/dst")
    assert (home / "dst" / "a.txt").read_text(encoding="utf-8") == "a"
    with pytest.raises(companion_module.PathDenied, match="already exists"):
        companion._copy("/home/d.txt", "/home/c.txt")
    huge = "x" * (companion_module.WRITE_FILE_MAX + 1)
    with pytest.raises(companion_module.PathDenied, match="Too large"):
        companion._write_file({"path": "/home/big.txt", "text": huge})
    outside = tmp_path / "outside"
    outside.mkdir()
    (home / "link").symlink_to(outside)
    with pytest.raises(companion_module.PathDenied):
        companion._write_file({"path": "/home/link/new.txt", "text": "no"})
    with pytest.raises(companion_module.PathDenied):
        companion._write_file({"path": "/home/../outside/x.txt", "text": "no"})
    (home / ".ssh").mkdir()
    with pytest.raises(companion_module.PathDenied, match="denied"):
        companion._write_file({"path": "/home/.ssh/id", "text": "no"})

    mounted, _home = _with_config(tmp_path / "other", body)
    mounted._write_file({"path": "/docs/a.txt", "text": "doc"})
    assert (docs / "a.txt").read_text(encoding="utf-8") == "doc"
    with pytest.raises(companion_module.PathDenied, match="read-only"):
        mounted._write_file({"path": "/locked/a.txt", "text": "no"})
    with pytest.raises(companion_module.PathDenied, match="mount root"):
        mounted._delete("/docs")


def test_a_write_command_not_in_the_allow_list_is_denied(tmp_path: Path) -> None:
    companion, _home = _with_config(tmp_path, "[paths]\nvirtual = false\n")

    async def scenario(port: int):
        backend, device = LanBackend(), _device(port)
        key = await backend.pair(device, CODE, DESK)
        socket, _cn, _sn = await _handshake(port)
        message = protocol.make_message(
            key, "command", {"command": "write_file", "args": {"path": "/home/a"}}
        )
        await socket.send(json.dumps(message))
        refused = json.loads(await socket.recv())
        await socket.close()
        return refused

    refused = _serve(companion, scenario)
    assert refused["code"] == "denied"
    assert "not available" in refused["reason"]


def test_a_public_peer_is_closed(tmp_path: Path) -> None:
    companion = _companion(tmp_path)

    class Socket:
        remote_address = ("8.8.8.8", 9)

        def __init__(self) -> None:
            self.closed = False

        async def close(self) -> None:
            self.closed = True

    socket = Socket()
    asyncio.run(companion.handle(socket))
    assert socket.closed
    assert companion_module.peer_allowed("192.168.1.9")
    assert companion_module.peer_allowed("127.0.0.1")


def test_service_renderers_use_the_given_paths(tmp_path: Path) -> None:
    program = ["/usr/bin/uv", "run", "--script", str(tmp_path / "agentic_companion.py")]
    log = tmp_path / "companion.log"
    plist = companion_module.render_plist(program, log)
    assert f"<string>{log}</string>" in plist
    assert "<key>RunAtLoad</key>" in plist and "<key>KeepAlive</key>" in plist
    assert f"<string>{program[0]}</string>" in plist
    unit = companion_module.render_unit(program)
    assert f"ExecStart={' '.join(program)}" in unit
    assert "Restart=on-failure" in unit
    command = companion_module.windows_command(program)
    assert companion_module.render_task_args(command) == [
        "schtasks",
        "/Create",
        "/TN",
        "AgenticCompanion",
        "/SC",
        "ONLOGON",
        "/RL",
        "LIMITED",
        "/TR",
        command,
        "/F",
    ]


def test_install_service_runs_the_os_command_and_not_the_real_one(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    calls: list[list[str]] = []
    monkeypatch.setattr(companion_module, "_run", lambda argv: calls.append(list(argv)))
    monkeypatch.setattr(companion_module.shutil, "which", lambda _name: "/usr/bin/uv")
    monkeypatch.setattr(companion_module.os, "getuid", lambda: 42)
    script = tmp_path / "src.py"
    script.write_text("print(1)\n", encoding="utf-8")
    state = tmp_path / "state"
    home = tmp_path / "home"

    monkeypatch.setattr(companion_module.platform, "system", lambda: "Darwin")
    companion_module.install_service(state, None, home=home, script_source=script)
    plist = home / "Library" / "LaunchAgents" / "com.agentic.companion.plist"
    assert plist.is_file()
    assert (state / "agentic_companion.py").read_text(encoding="utf-8") == "print(1)\n"
    assert calls == [["launchctl", "bootstrap", "gui/42", str(plist)]]

    calls.clear()
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Linux")
    companion_module.install_service(state, None, home=home, script_source=script)
    assert calls[0] == ["systemctl", "--user", "daemon-reload"]
    assert calls[1] == ["systemctl", "--user", "enable", "--now", "agentic-companion"]
    assert "loginctl enable-linger" in capsys.readouterr().out

    calls.clear()
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")
    companion_module.install_service(state, None, home=home, script_source=script)
    assert calls[0][0:4] == ["schtasks", "/Create", "/TN", "AgenticCompanion"]


def test_show_code_reads_the_file_and_ask_is_refused_for_the_service(
    tmp_path: Path,
) -> None:
    companion_module.write_pending_code(tmp_path, "424242")
    path = tmp_path / "pending-code"
    assert oct(path.stat().st_mode & 0o777) == "0o600"
    os.utime(path, (0, 0))
    assert companion_module.show_code(tmp_path) == "424242"
    with pytest.raises(SystemExit):
        companion_module.parse_args(["--ask", "--service"])


def test_dump_config_round_trips_including_a_windows_path(tmp_path: Path) -> None:
    folder = tmp_path / "docs"
    folder.mkdir()
    text = "\n".join(
        [
            "[server]",
            'name = "PC"',
            "port = 7788",
            "[paths]",
            "virtual = true",
            'deny = [".extra"]',
            "[[paths.mount]]",
            'name = "docs"',
            f"real = '{folder}'",
            "read_only = true",
            "[tools]",
            'allow = ["ping", "write_file"]',
            "[local_tool.echo]",
            'description = "Echo"',
            'argv = ["echo", "hi"]',
            'params = { who = "^[A-Za-z]+$" }',
        ]
    )
    loaded = companion_module.load_config(text + "\n")
    assert companion_module.load_config(companion_module.dump_config(loaded)) == loaded
    windows = dict(loaded)
    windows["mounts"] = [
        {"name": "docs", "real": "C:\\Users\\x", "read_only": True}
    ]
    dumped = companion_module.dump_config(windows)
    assert "C:\\Users\\x" in dumped
    assert "'C:\\Users\\x'" in dumped or '"C:\\\\Users\\\\x"' in dumped
    again = companion_module.load_config(dumped)
    assert again["mounts"][0]["real"] == "C:\\Users\\x"
    assert again["mounts"][0]["read_only"] is True


def test_config_issues_names_a_bad_file_and_a_missing_folder(tmp_path: Path) -> None:
    broken = companion_module.config_issues("virtual = true\n")
    assert broken and "Unknown config key" in broken[0]
    missing = tmp_path / "gone"
    text = "\n".join(
        [
            "[paths]",
            "virtual = true",
            "[[paths.mount]]",
            'name = "docs"',
            f"real = '{missing}'",
            "read_only = true",
            "[tools]",
            'allow = ["write_file"]',
        ]
    )
    issues = companion_module.config_issues(text + "\n")
    assert any("missing" in item for item in issues)
    assert any("no folder" in item for item in issues)


def test_sync_code_adopts_the_file_and_pairing_removes_it(tmp_path: Path) -> None:
    companion = _companion(tmp_path)
    companion_module.write_pending_code(companion.state_dir, "111111")
    companion._sync_code()
    assert companion.code == "111111"
    server, client = "aa" * 16, "bb" * 16
    key = companion_module.derive_key("111111", server, client)
    proof = companion_module.pair_proof(
        key, companion_module.PROOF_CLIENT, server, client
    )
    reply = companion._pair({"proof": proof}, "ab" * 16, server, client)
    assert reply["type"] == "paired"
    assert not (companion.state_dir / "pending-code").is_file()


def test_forget_pair_is_reloaded_from_the_file(tmp_path: Path) -> None:
    companion = _companion(tmp_path)
    desk = "abcdef01" + "ff" * 8
    companion._pairs[desk] = "aa"
    companion._save_pairs()
    assert companion_module.read_pairs(companion.state_dir) == [{"id": "abcdef01"}]
    assert "aa" not in json.dumps(companion_module.read_pairs(companion.state_dir))
    companion_module.forget_pair(companion.state_dir, "abcdef01")
    companion._pairs_mtime = None
    companion._reload_pairs()
    assert desk not in companion._pairs


def test_service_state_and_restart_use_the_os_command(
    tmp_path: Path, monkeypatch
) -> None:
    home = tmp_path / "home"
    calls: list[list[str]] = []

    def probe(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(argv))
        code = 0 if calls else 1
        stdout = b"Status: Running\n" if "schtasks" in argv else b"active\n"
        return subprocess.CompletedProcess(argv, code, stdout, b"")

    monkeypatch.setattr(companion_module, "_probe", probe)
    monkeypatch.setattr(companion_module.os, "getuid", lambda: 7)
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Darwin")
    assert companion_module.service_state(home) == "absent"
    plist = home / "Library" / "LaunchAgents" / "com.agentic.companion.plist"
    plist.parent.mkdir(parents=True)
    plist.write_text("plist", encoding="utf-8")
    assert companion_module.service_state(home) == "running"
    calls.clear()

    def stopped(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 1, b"Ready\n", b"")

    monkeypatch.setattr(companion_module, "_probe", stopped)
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")
    assert companion_module.service_state(home) == "absent"
    calls.clear()

    def listed(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
        calls.append(list(argv))
        return subprocess.CompletedProcess(argv, 0, b"Status: Ready\n", b"")

    monkeypatch.setattr(companion_module, "_probe", listed)
    assert companion_module.service_state(home) == "installed"
    calls.clear()

    def running(argv: list[str]) -> subprocess.CompletedProcess[bytes]:
        return subprocess.CompletedProcess(argv, 0, b"Status: Running\n", b"")

    monkeypatch.setattr(companion_module, "_probe", running)
    assert companion_module.service_state(home) == "running"

    unit = home / ".config" / "systemd" / "user" / "agentic-companion.service"
    unit.parent.mkdir(parents=True)
    unit.write_text("unit", encoding="utf-8")
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Linux")
    monkeypatch.setattr(
        companion_module,
        "_probe",
        lambda argv: subprocess.CompletedProcess(argv, 0, b"inactive\n", b""),
    )
    assert companion_module.service_state(home) == "installed"
    monkeypatch.setattr(
        companion_module,
        "_probe",
        lambda argv: subprocess.CompletedProcess(argv, 0, b"active\n", b""),
    )
    assert companion_module.service_state(home) == "running"

    ran: list[list[str]] = []
    monkeypatch.setattr(companion_module, "_run", lambda argv: ran.append(list(argv)))
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Darwin")
    companion_module.restart_service()
    assert ran == [["launchctl", "kickstart", "-k", "gui/7/com.agentic.companion"]]
    ran.clear()
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Linux")
    companion_module.restart_service()
    assert ran == [["systemctl", "--user", "restart", "agentic-companion"]]
    ran.clear()
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")
    companion_module.restart_service()
    assert ran == [
        ["schtasks", "/End", "/TN", "AgenticCompanion"],
        ["schtasks", "/Run", "/TN", "AgenticCompanion"],
    ]


def test_install_service_copies_the_tui_beside_the_script(
    tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setattr(companion_module, "_run", lambda _argv: None)
    monkeypatch.setattr(companion_module.shutil, "which", lambda _name: "/usr/bin/uv")
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Linux")
    script = tmp_path / "agentic_companion.py"
    script.write_text("print(1)\n", encoding="utf-8")
    (tmp_path / "companion_tui.py").write_text("print(2)\n", encoding="utf-8")
    state = tmp_path / "state"
    companion_module.install_service(
        state, None, home=tmp_path / "home", script_source=script
    )
    assert (state / "companion_tui.py").read_text(encoding="utf-8") == "print(2)\n"


def _install_on_windows(tmp_path: Path, monkeypatch, run) -> None:
    monkeypatch.setattr(companion_module, "_run", run)
    monkeypatch.setattr(companion_module.shutil, "which", lambda _name: "/usr/bin/uv")
    monkeypatch.setattr(companion_module.platform, "system", lambda: "Windows")
    script = tmp_path / "src.py"
    script.write_text("print(1)\n", encoding="utf-8")
    companion_module.install_service(
        tmp_path / "state", None, home=tmp_path / "home", script_source=script
    )


def test_install_service_windows_starts_the_task_after_create(
    tmp_path: Path, monkeypatch
) -> None:
    calls: list[list[str]] = []
    _install_on_windows(tmp_path, monkeypatch, lambda argv: calls.append(list(argv)))
    assert calls[0][0:2] == ["schtasks", "/Create"]
    assert calls[1] == ["schtasks", "/Run", "/TN", "AgenticCompanion"]
    assert len(calls) == 2


def test_install_service_windows_create_failure_asks_for_administrator(
    tmp_path: Path, monkeypatch
) -> None:
    calls: list[list[str]] = []

    def refuse(argv: list[str]) -> None:
        calls.append(list(argv))
        raise subprocess.CalledProcessError(1, argv)

    with pytest.raises(companion_module.ConfigError, match="Administrator"):
        _install_on_windows(tmp_path, monkeypatch, refuse)
    assert len(calls) == 1
