"""The companion terminal UI, driven headless with Textual's pilot."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from textual.widgets import (
    Button,
    DataTable,
    Input,
    RadioButton,
    SelectionList,
    TabbedContent,
)

ROOT = Path(__file__).resolve().parent.parent
TERMINAL = (120, 40)
DESK_ID = "abcdef0123456789"
SHORT_ID = DESK_ID[:8]


def _load_tui():
    spec = importlib.util.spec_from_file_location(
        "companion_tui_under_test", ROOT / "companion" / "companion_tui.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


tui = _load_tui()


@pytest.fixture(autouse=True)
def fake_os(monkeypatch):
    """Nothing here may call launchctl, systemctl or schtasks."""
    monkeypatch.setattr(tui.companion, "service_state", lambda home=None: "absent")
    monkeypatch.setattr(tui.companion, "probe_running", lambda *a, **k: False)
    monkeypatch.setattr(tui.companion, "detect_ports", lambda: [])


def _app(tmp_path: Path):
    config = tmp_path / tui.companion.CONFIG_NAME
    return tui.CompanionTui(tmp_path, config), config


def _run(tmp_path: Path, script):
    app, config = _app(tmp_path)

    async def go():
        async with app.run_test(size=TERMINAL) as pilot:
            await pilot.pause()
            await script(app, pilot)

    asyncio.run(go())
    return config


def test_chosen_folders_saved_as_virtual(tmp_path):
    async def script(app, pilot):
        app.query_one("#mode-chosen", RadioButton).value = True
        await pilot.pause()
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    assert tui.companion.load_config(config.read_text())["virtual"] is True


def test_reserved_mount_name_blocks_save(tmp_path):
    async def script(app, pilot):
        app.query_one("#mode-chosen", RadioButton).value = True
        await pilot.pause()
        app.edit_mount(None)
        await pilot.pause()
        dialog = app.screen
        dialog.query_one("#mount-name", Input).value = "device"
        dialog.query_one("#mount-real", Input).value = str(tmp_path)
        await pilot.pause()
        assert "reserved" in dialog.problem_text
        assert dialog.query_one("#mount-ok", Button).disabled
        dialog.dismiss(None)
        await pilot.pause()
        app.draft.mounts.append(
            {"name": "device", "real": str(tmp_path), "read_only": True}
        )
        app.refresh_bar()
        await pilot.pause()
        assert app.query_one("#save", Button).disabled
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    assert not config.exists()


def test_tools_preset_sets_allow(tmp_path):
    async def script(app, pilot):
        app.query_one(TabbedContent).active = "tools"
        await pilot.pause()
        await pilot.click("#preset-read")
        await pilot.pause()
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    allow = tui.companion.load_config(config.read_text())["allow"]
    expected = (*tui.companion.DEFAULT_ALLOW, "list_dir", "read_file")
    assert set(allow) == set(expected)


def test_new_code_changes_pending_code(tmp_path):
    pending = tmp_path / tui.companion.PENDING_CODE
    assert not pending.exists()

    async def script(app, pilot):
        app.new_code()
        await pilot.pause()

    _run(tmp_path, script)
    second = tui.companion.show_code(tmp_path)
    assert len(second) == tui.companion.CODE_DIGITS
    assert second.isdigit()
    assert pending.is_file()


def test_unpair_removes_desk(tmp_path):
    (tmp_path / "pairs.json").write_text(json.dumps({DESK_ID: "key"}))

    async def script(app, pilot):
        app.refresh_status()
        await pilot.pause()
        assert app.query_one("#pairs-table", DataTable).row_count == 1
        app.action_unpair()
        await pilot.pause()

    _run(tmp_path, script)
    assert tui.companion.read_pairs(tmp_path) == []


def test_save_is_loadable_and_keeps_backup(tmp_path):
    async def script(app, pilot):
        app.query_one("#name", Input).value = "Desk one"
        await pilot.pause()
        app.action_save()
        await pilot.pause()
        app.query_one("#name", Input).value = "Desk two"
        await pilot.pause()
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    assert tui.companion.load_config(config.read_text())["name"] == "Desk two"
    backup = config.with_name(config.name + tui.BACKUP_SUFFIX)
    assert tui.companion.load_config(backup.read_text())["name"] == "Desk one"


def test_check_prints_status(tmp_path, capsys):
    code = tui.main(["--check", "--state-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert code == 0
    assert "Status: Not running" in out
    assert "no issues" in out


UNO = {
    "port": "COM3",
    "vid_pid": "2341:0043",
    "description": "Arduino Uno",
    "board_guess": "Arduino Uno",
}
BARE = {"port": "/dev/ttyX", "vid_pid": "", "description": "", "board_guess": ""}
DEVICE = {
    "name": "blinker",
    "commands": [
        {"name": "get_temp", "args": [], "description": "Read temperature"},
        {"name": "set_led", "args": [], "description": "Switch the LED"},
    ],
}


def _fake_ports(monkeypatch, *ports):
    monkeypatch.setattr(tui.companion, "detect_ports", lambda: list(ports))


async def _open_ports(app, pilot):
    app.query_one(TabbedContent).active = "ports"
    await pilot.pause()
    app.query_one("#ports-table", DataTable).focus()
    await pilot.pause()


async def _toggle(app, pilot, answer=None):
    await pilot.press("space")
    await pilot.pause()
    if answer is not None:
        await pilot.click(f"#{answer}")
        await pilot.pause()


def _saved(config):
    return tui.companion.load_config(config.read_text())


def test_toggle_allow_writes_vid_pid_entry(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, UNO)

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    assert "[[ports.allow]]" in config.read_text()
    assert _saved(config)["ports"] == [
        {"port": "", "vid_pid": "2341:0043", "commands": None}
    ]


def test_toggle_allow_uses_port_name_without_vid_pid(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, BARE)

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        assert app.query_one("#ports-table", DataTable).get_row_at(0)[4] == "yes"
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    assert _saved(config)["ports"] == [
        {"port": "/dev/ttyX", "vid_pid": "", "commands": None}
    ]


def test_tool_names_added_after_confirmation_once(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, UNO, BARE)

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_YES)
        await pilot.press("down")
        await _toggle(app, pilot)
        assert not isinstance(app.screen, tui.ToolsQuestion)
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    saved = _saved(config)
    for name in tui.companion.SERIAL_TOOLS:
        assert saved["allow"].count(name) == 1
    assert len(saved["ports"]) == 2


def test_tool_names_not_added_when_owner_says_no(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, UNO)

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        app.action_save()
        await pilot.pause()

    saved = _saved(_run(tmp_path, script))
    assert len(saved["ports"]) == 1
    assert not set(tui.companion.SERIAL_TOOLS) & set(saved["allow"])


def test_describe_fills_checklist(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, UNO)
    monkeypatch.setattr(
        tui.companion.SerialHub, "describe", lambda self, port, refresh=False: DEVICE
    )

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        await app.action_describe_port()
        await pilot.pause()
        commands = app.query_one("#command-list", SelectionList)
        assert commands.option_count == 2
        assert set(commands.selected) == {"get_temp", "set_led"}
        await pilot.click("#cmd-read")
        await pilot.pause()
        assert commands.selected == ["get_temp"]
        app.action_save()
        await pilot.pause()

    config = _run(tmp_path, script)
    assert _saved(config)["ports"][0]["commands"] == ("get_temp",)


def test_describe_refused_while_companion_runs(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, UNO)
    monkeypatch.setattr(tui.companion, "probe_running", lambda *a, **k: True)
    calls = []
    monkeypatch.setattr(
        tui.companion.SerialHub,
        "describe",
        lambda self, port, refresh=False: calls.append(port) or DEVICE,
    )

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        await app.action_describe_port()
        await pilot.pause()
        assert app.port_status == tui.RUNNING_TEXT
        assert app.port_status == (
            "Stop the companion, or describe from Agentic "
            "(`device_ports describe`)."
        )

    _run(tmp_path, script)
    assert calls == []


def test_running_describe_shows_cached_commands(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, UNO)
    monkeypatch.setattr(tui.companion, "probe_running", lambda *a, **k: True)
    cache = tmp_path / tui.companion.PORT_CACHE
    cache.write_text(json.dumps({"COM3": DEVICE}))

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        await app.action_describe_port()
        await pilot.pause()
        assert app.query_one("#command-list", SelectionList).option_count == 2

    _run(tmp_path, script)


def test_save_round_trips_ports_and_idle(tmp_path):
    config = tmp_path / tui.companion.CONFIG_NAME
    config.write_text(
        '[server]\nname = "Desk"\nport = 8765\n[paths]\nvirtual = false\n'
        'deny = []\n[tools]\nallow = ["list_ports"]\n[ports]\n'
        "idle_close_s = 30\n[[ports.allow]]\nvid_pid = '2341:0043'\n"
        "commands = ['get_temp']\n[[ports.allow]]\nport = 'COM9'\n"
    )

    async def script(app, pilot):
        app.query_one("#name", Input).value = "Desk two"
        await pilot.pause()
        app.action_save()
        await pilot.pause()

    _run(tmp_path, script)
    saved = _saved(config)
    assert saved["idle_close_s"] == 30
    assert saved["ports"] == [
        {"port": "", "vid_pid": "2341:0043", "commands": ("get_temp",)},
        {"port": "COM9", "vid_pid": "", "commands": None},
    ]


def test_check_lists_allowed_ports(tmp_path, capsys):
    config = tmp_path / tui.companion.CONFIG_NAME
    config.write_text(
        '[server]\nname = "Desk"\nport = 8765\n[paths]\nvirtual = false\n'
        "deny = []\n[tools]\nallow = []\n[ports]\n"
        "[[ports.allow]]\nvid_pid = '2341:0043'\n[[ports.allow]]\nport = 'COM9'\n"
    )
    tui.main(["--check", "--state-dir", str(tmp_path)])
    out = capsys.readouterr().out
    assert "Allowed ports: 2341:0043, COM9" in out


FTDI = {
    "port": "COM5",
    "vid_pid": "0403:6001",
    "description": "USB Serial Port",
    "board_guess": "FTDI",
}


def test_tui_script_deps_include_pyserial():
    head = (ROOT / "companion" / "companion_tui.py").read_text().splitlines()[:4]
    deps = next(line for line in head if line.startswith("# dependencies"))
    assert "pyserial>=3.5" in deps


class FakeHub:
    """Opens on describe and refuses a second open until close."""

    allowed = staticmethod(tui.companion.SerialHub.allowed)
    is_open = False
    closes = 0

    def __init__(self, state_dir, config):
        pass

    def describe(self, port, refresh=False):
        if FakeHub.is_open:
            raise PermissionError(13, "Access is denied.")
        FakeHub.is_open = True
        return DEVICE

    def close(self):
        FakeHub.is_open = False
        FakeHub.closes += 1


def test_describe_twice_closes_the_port_between_calls(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, FTDI)
    monkeypatch.setattr(tui.companion, "SerialHub", FakeHub)
    FakeHub.is_open = False
    FakeHub.closes = 0

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_NO)
        await app.action_describe_port()
        assert FakeHub.is_open is False
        await app.action_describe_port()
        assert FakeHub.is_open is False
        assert app.device == DEVICE

    _run(tmp_path, script)
    assert FakeHub.closes == 2


def test_save_keeps_allowed_port_and_serial_tools(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, FTDI)
    config = tmp_path / tui.companion.CONFIG_NAME
    config.write_text(tui.companion.CONFIG_EXAMPLE, encoding="utf-8")

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot, tui.TOOLS_YES)
        await pilot.press("ctrl+s")
        await pilot.pause()

    _run(tmp_path, script)
    text = config.read_text()
    assert "[[ports.allow]]\nvid_pid = '0403:6001'" in text
    assert "# [[ports.allow]]" not in text
    saved = _saved(config)
    assert saved["ports"][0]["vid_pid"] == "0403:6001"
    assert set(tui.companion.SERIAL_TOOLS) <= set(saved["allow"])


def test_save_while_tools_question_is_open_still_writes_ports(tmp_path, monkeypatch):
    _fake_ports(monkeypatch, FTDI)
    config = tmp_path / tui.companion.CONFIG_NAME
    config.write_text(tui.companion.CONFIG_EXAMPLE, encoding="utf-8")

    async def script(app, pilot):
        await _open_ports(app, pilot)
        await _toggle(app, pilot)
        assert isinstance(app.screen, tui.ToolsQuestion)
        await pilot.press("ctrl+s")
        await pilot.pause()

    _run(tmp_path, script)
    saved = _saved(config)
    assert saved["ports"][0]["vid_pid"] == "0403:6001"
    assert set(tui.companion.SERIAL_TOOLS) <= set(saved["allow"])
