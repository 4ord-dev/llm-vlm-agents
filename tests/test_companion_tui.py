"""The companion terminal UI, driven headless with Textual's pilot."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import sys
from pathlib import Path

import pytest
from textual.widgets import Button, DataTable, Input, RadioButton, TabbedContent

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
