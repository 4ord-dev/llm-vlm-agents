"""Viewer saves: trust, a stale file, a .bak, and one remote write."""

from __future__ import annotations

import stat
from pathlib import Path

import pytest

from agent_project.consts import BAK_SUFFIX, WRITE_MODE_REPLACE
from agent_project.devices.backends.mock import VIRTUAL_NAME, MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.save import (
    CONFLICT_MESSAGE,
    REFUSED_READ_ONLY,
    REFUSED_UNTRUSTED,
    SAVE_CONFLICT,
    SAVE_OK,
    SAVE_REFUSED,
    FileStamp,
    OpenWatch,
    file_changes,
    save_file,
    take_stamp,
)
from agent_project.files.viewer import TrustStore
from agent_project.mounts import Store
from agent_project.policy import PolicyState
from agent_project.write_tools import write_text_file

PHONE = "dev-1"
HOME_NOTE = "/device/dev-1/home/note.txt"
NOTE = "/data/note.md"


@pytest.fixture(autouse=True)
def _quiet_changes():
    file_changes().clear()
    yield
    file_changes().clear()


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


def test_local_save_keeps_endings_and_a_backup(store: Store, tmp_path: Path) -> None:
    host = tmp_path / "data" / "note.md"
    original = b"\xef\xbb\xbfhello\r\n"
    host.write_bytes(original)
    trust = TrustStore()
    trust.trust_path("/data")
    stamp = take_stamp(store, None, NOTE)
    result = save_file(store, None, trust, NOTE, "hello\nthere\n", stamp)
    assert result.status == SAVE_OK
    assert host.read_bytes() == b"\xef\xbb\xbfhello\r\nthere\r\n"
    assert host.with_name(f"note.md{BAK_SUFFIX}").read_bytes() == original
    assert result.stamp is not None
    assert not _differs_from_disk(store, result.stamp)


def test_untrusted_and_stale_and_read_only_do_not_write(
    store: Store, tmp_path: Path
) -> None:
    host = tmp_path / "data" / "note.md"
    host.write_text("one\n", encoding="utf-8")
    stamp = take_stamp(store, None, NOTE)
    refused = save_file(store, None, TrustStore(), NOTE, "nope\n", stamp)
    assert refused.status == SAVE_REFUSED
    assert refused.message == REFUSED_UNTRUSTED
    assert host.read_text(encoding="utf-8") == "one\n"
    host.write_text("two\n", encoding="utf-8")
    trust = TrustStore()
    trust.trust_file(NOTE)
    conflict = save_file(store, None, trust, NOTE, "three\n", stamp)
    assert conflict.status == SAVE_CONFLICT
    assert conflict.message == CONFLICT_MESSAGE
    assert host.read_text(encoding="utf-8") == "two\n"
    assert not host.with_name(f"note.md{BAK_SUFFIX}").exists()
    host.chmod(stat.S_IRUSR | stat.S_IRGRP | stat.S_IROTH)
    fresh = take_stamp(store, None, NOTE)
    blocked = save_file(store, None, trust, NOTE, "four\n", fresh)
    assert blocked.status == SAVE_REFUSED
    assert blocked.message == REFUSED_READ_ONLY
    assert host.read_text(encoding="utf-8") == "two\n"


def test_remote_save_writes_once_and_a_read_only_root_does_not(
    store: Store, hub: DeviceHub
) -> None:
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    trust = TrustStore()
    trust.trust_file(HOME_NOTE)
    stamp = take_stamp(store, hub, HOME_NOTE)
    hub.backend.files["/home/note.txt"] = "edited on the phone"
    conflict = save_file(store, hub, trust, HOME_NOTE, "from the desk\n", stamp)
    assert conflict.status == SAVE_CONFLICT
    assert hub.backend.files["/home/note.txt"] == "edited on the phone"
    fresh = take_stamp(store, hub, HOME_NOTE)
    before = _writes(hub)
    saved = save_file(store, hub, trust, HOME_NOTE, "from the desk\n", fresh)
    assert saved.status == SAVE_OK
    assert _writes(hub) == before + 1
    assert hub.backend.files["/home/note.txt"] == "from the desk\n"
    assert "/home/note.txt.bak" not in hub.backend.files
    _refuse_read_only_root(store, hub, trust)


def test_agent_write_and_a_later_poll_emit_file_changed(
    store: Store, tmp_path: Path, yes_gate, hub: DeviceHub
) -> None:
    host = tmp_path / "data" / "note.md"
    host.write_text("old\n", encoding="utf-8")
    seen: list[str] = []
    file_changes().subscribe(seen.append)
    write_text_file(
        store, NOTE, "next", WRITE_MODE_REPLACE, yes_gate, PolicyState()
    )
    assert seen == [NOTE]
    watch = OpenWatch(store, NOTE)
    assert watch.poll() is False
    host.write_text("outside\n", encoding="utf-8")
    assert watch.poll() is True
    assert watch.poll() is False
    assert seen == [NOTE, NOTE]
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    remote = OpenWatch(store, HOME_NOTE, hub)
    assert remote.poll() is False
    hub.backend.files["/home/note.txt"] = "changed there"
    assert remote.poll() is True
    assert seen[-1] == HOME_NOTE


def _writes(hub: DeviceHub) -> int:
    return sum(1 for item in hub.backend.delivered if item[1] == "write_file")


def _differs_from_disk(store: Store, stamp: FileStamp) -> bool:
    current = take_stamp(store, None, stamp.virtual)
    return current.digest != stamp.digest or current.mtime_ns != stamp.mtime_ns


def _refuse_read_only_root(store: Store, hub: DeviceHub, trust: TrustStore) -> None:
    hub.backend.include_virtual = True
    hub.discover(1)
    device = next(item for item in hub.list_devices() if item.name == VIRTUAL_NAME)
    hub.pair(device.id, MOCK_CODE)
    hub.connect(device.id)
    virtual = f"/device/{device.id}/docs/ro.txt"
    trust.trust_file(virtual)
    stamp = take_stamp(store, hub, virtual)
    before = _writes(hub)
    result = save_file(store, hub, trust, virtual, "nope\n", stamp)
    assert result.status == SAVE_REFUSED
    assert result.message == REFUSED_READ_ONLY
    assert _writes(hub) == before
    assert hub.backend.files["/docs/ro.txt"] == "locked"
