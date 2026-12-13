"""Companion self-update: hashes, rollback, and a grant before anything is sent."""

from __future__ import annotations

import hashlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from agent_project import keychain
from agent_project.confirm import ConfirmationGate
from agent_project.consts import STATUS_CONFIRMATION_REQUIRED, STATUS_DENIED, STATUS_OK
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.companion_update import MANUAL_UPDATE, push_update
from agent_project.devices.constants import MOCK_CODE, UPDATE_ACTION
from agent_project.devices.hub import DeviceHub

ROOT = Path(__file__).resolve().parent.parent
PHONE = "dev-1"
OLD = b"old-script\n"
KEEP_TOML = b"keep = true\n"
KEEP_PAIRS = b"[]\n"
KEEP_PORTS = b"{}\n"


def _load():
    spec = importlib.util.spec_from_file_location(
        "agentic_companion_update_test", ROOT / "companion" / "agentic_companion.py"
    )
    module = importlib.util.module_from_spec(spec)
    sys.modules["agentic_companion_update_test"] = module
    spec.loader.exec_module(module)
    return module


companion = _load()


@pytest.fixture(autouse=True)
def no_keychain(monkeypatch):
    monkeypatch.setattr(keychain, "_backend", lambda: None)


def _state(tmp_path: Path) -> Path:
    folder = tmp_path / "state"
    folder.mkdir()
    (folder / "agentic_companion.py").write_bytes(OLD)
    (folder / "companion.toml").write_bytes(KEEP_TOML)
    (folder / "pairs.json").write_bytes(KEEP_PAIRS)
    (folder / "ports-cache.json").write_bytes(KEEP_PORTS)
    return folder


def _kept(folder: Path) -> None:
    assert (folder / "companion.toml").read_bytes() == KEEP_TOML
    assert (folder / "pairs.json").read_bytes() == KEEP_PAIRS
    assert (folder / "ports-cache.json").read_bytes() == KEEP_PORTS


def _record(name: str, data: bytes) -> dict[str, object]:
    return {
        "name": name,
        "sha256": hashlib.sha256(data).hexdigest(),
        "size": len(data),
    }


def test_a_bad_hash_is_rejected_and_config_stays(tmp_path: Path) -> None:
    state = _state(tmp_path)
    companion.begin_update(state, "3", [_record("agentic_companion.py", b"nope")])
    companion.write_update_chunk(state, "agentic_companion.py", 0, b"xxxx")
    with pytest.raises(ValueError, match="hash"):
        companion.finish_update(state, lambda: True)
    assert (state / "agentic_companion.py").read_bytes() == OLD
    _kept(state)


def test_a_failed_start_restores_the_backup(tmp_path: Path) -> None:
    state = _state(tmp_path)
    data = b"new-script\n"
    companion.begin_update(state, "3", [_record("agentic_companion.py", data)])
    companion.write_update_chunk(state, "agentic_companion.py", 0, data)
    with pytest.raises(ValueError, match="restored"):
        companion.finish_update(state, lambda: False)
    assert (state / "agentic_companion.py").read_bytes() == OLD
    _kept(state)


def test_an_unpaired_update_is_refused(tmp_path: Path) -> None:
    state = _state(tmp_path)
    with pytest.raises(ValueError, match="not paired"):
        companion.finish_update(state, lambda: True, paired=False)
    assert (state / "agentic_companion.py").read_bytes() == OLD


def test_config_names_are_refused(tmp_path: Path) -> None:
    state = _state(tmp_path)
    with pytest.raises(ValueError, match="Refusing"):
        companion.begin_update(state, "3", [_record("companion.toml", KEEP_TOML)])
    _kept(state)


def test_restart_commands_are_planned_and_not_launched(monkeypatch) -> None:
    monkeypatch.setattr(companion.platform, "system", lambda: "Windows")
    commands = companion.restart_commands()
    assert commands[0] == ["schtasks", "/End", "/TN", "AgenticCompanion"]
    assert commands[1][:3] == ["schtasks", "/Run", "/TN"]


def _hub(tmp_path: Path) -> tuple[DeviceHub, MockBackend]:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    return hub, backend


def test_without_a_grant_nothing_is_sent(tmp_path: Path) -> None:
    hub, backend = _hub(tmp_path)
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        before = [item[1] for item in backend.delivered]
        result = push_update(hub, PHONE, ConfirmationGate())
        assert result.status == STATUS_CONFIRMATION_REQUIRED
        assert [item[1] for item in backend.delivered] == before
    finally:
        hub.close()


def test_a_successful_update_swaps_files_and_restarts(tmp_path: Path) -> None:
    hub, backend = _hub(tmp_path)
    state = _state(tmp_path)
    backend.update_dir = state
    gate = ConfirmationGate()
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        device = hub.device(PHONE)
        subject = f"Update companion on {device.name}?"
        gate.grant(UPDATE_ACTION, subject)
        result = push_update(hub, PHONE, gate)
        assert result.status == STATUS_OK
        bundled = (ROOT / "companion" / "agentic_companion.py").read_bytes()
        assert (state / "agentic_companion.py").read_bytes() == bundled
        _kept(state)
        assert backend.restart_calls == ["restart"]
        assert hub.device(PHONE).companion_version == companion.COMPANION_VERSION
    finally:
        hub.close()


def test_a_failed_start_from_the_desk_rolls_back(tmp_path: Path) -> None:
    hub, backend = _hub(tmp_path)
    state = _state(tmp_path)
    backend.update_dir = state
    backend.restart_fails = True
    gate = ConfirmationGate()
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        gate.grant(UPDATE_ACTION, f"Update companion on {hub.device(PHONE).name}?")
        result = push_update(hub, PHONE, gate)
        assert result.status != STATUS_OK
        assert "restored" in result.text
        assert (state / "agentic_companion.py").read_bytes() == OLD
        _kept(state)
    finally:
        hub.close()


def test_an_old_companion_gets_manual_steps_and_nothing_is_sent(
    tmp_path: Path,
) -> None:
    hub, backend = _hub(tmp_path)
    backend.hide_update = True
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        before = len(backend.delivered)
        result = push_update(hub, PHONE, ConfirmationGate())
        assert result.status == STATUS_DENIED
        assert json.loads(result.text)["message"] == MANUAL_UPDATE
        assert len(backend.delivered) == before
    finally:
        hub.close()


def test_an_unpaired_device_is_not_sent_an_update(tmp_path: Path) -> None:
    hub, backend = _hub(tmp_path)
    try:
        hub.discover(1)
        result = push_update(hub, PHONE, ConfirmationGate())
        assert result.status == STATUS_DENIED
        assert "not paired" in result.text
        assert not any(item[1] == "update_companion" for item in backend.delivered)
    finally:
        hub.close()
