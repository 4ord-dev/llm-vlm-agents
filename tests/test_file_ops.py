"""Create, rename, move, copy, and trash on virtual paths."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_project.devices.backends.mock import VIRTUAL_NAME, MockBackend
from agent_project.devices.constants import CMD_COPY, MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.ops import (
    CHOICE_CANCEL,
    CHOICE_KEEP,
    CHOICE_REPLACE,
    OP_CANCELLED,
    OP_DENIED,
    OP_ERROR,
    OP_EXISTS,
    OP_INVALID,
    OP_MISSING,
    OP_OFFLINE,
    OP_OK,
    OP_READ_ONLY,
    OP_TRUST,
    OP_UNSUPPORTED,
    FileOps,
)
from agent_project.files.save import file_changes, path_moves, path_removals
from agent_project.files.tree import FileTree, folder_changes
from agent_project.files.viewer import TrustStore
from agent_project.mounts import Store

PHONE = "dev-1"
HOME = "/device/dev-1/home"
LOCKED_MODE = 0o555
OPEN_MODE = 0o755


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


def _ops(store: Store, hub: DeviceHub | None = None) -> tuple[FileOps, TrustStore]:
    trust = TrustStore()
    trust.trust_path("/data")
    trust.trust_path("/notes")
    return FileOps(store, hub, trust), trust


def _phone(hub: DeviceHub) -> None:
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)


def test_local_create_rename_move_and_copy(store: Store, tmp_path: Path) -> None:
    ops, _trust = _ops(store)
    host = tmp_path / "data"
    seen: list[str] = []
    folder_changes().subscribe(seen.append)
    made = ops.create_file("/data", "plain.txt")
    assert made.status == OP_OK
    assert made.path == "/data/plain.txt"
    assert (host / "plain.txt").read_bytes() == b""
    assert "/data" in seen
    folder = ops.create_folder("/data", "docs")
    assert folder.status == OP_OK
    assert (host / "docs").is_dir()
    renamed = ops.rename("/data/plain.txt", "named.txt")
    assert renamed.status == OP_OK
    assert (host / "named.txt").is_file()
    moved = ops.move("/data/named.txt", "/data/docs")
    assert moved.path == "/data/docs/named.txt"
    assert not (host / "named.txt").exists()
    copied = ops.copy("/data/docs/named.txt", "/notes")
    assert copied.status == OP_OK
    assert (tmp_path / "notes" / "named.txt").is_file()
    assert (host / "docs" / "named.txt").is_file()


def test_invalid_names_and_denied_paths_are_refused(
    store: Store, tmp_path: Path
) -> None:
    ops, _trust = _ops(store)
    host = tmp_path / "data"
    for name in ("", ".", "..", "a/b", "a\\b", "has\x00nul"):
        assert ops.create_file("/data", name).status == OP_INVALID
    assert ops.create_file("/data", ".ssh").status == OP_DENIED
    secret = host / ".ssh"
    secret.mkdir()
    (secret / "id").write_text("x", encoding="utf-8")
    refused = ops.delete("/data/.ssh/id")
    assert refused.status == OP_DENIED
    assert (secret / "id").is_file()
    missing = ops.delete("/data/no-such.txt")
    assert missing.status == OP_MISSING


def test_a_name_that_exists_asks_then_keeps_or_replaces(
    store: Store, tmp_path: Path
) -> None:
    ops, _trust = _ops(store)
    host = tmp_path / "data"
    original = (host / "inbox.md").read_text(encoding="utf-8")
    clash = ops.create_file("/data", "inbox.md")
    assert clash.status == OP_EXISTS
    assert clash.path == "/data/inbox.md"
    cancelled = ops.create_file("/data", "inbox.md", CHOICE_CANCEL)
    assert cancelled.status == OP_CANCELLED
    assert (host / "inbox.md").read_text(encoding="utf-8") == original
    kept = ops.create_file("/data", "inbox.md", CHOICE_KEEP)
    assert kept.path == "/data/inbox copy.md"
    assert (host / "inbox copy.md").read_bytes() == b""
    again = ops.create_file("/data", "inbox.md", CHOICE_KEEP)
    assert again.path == "/data/inbox copy 2.md"
    replaced = ops.create_file("/data", "inbox.md", CHOICE_REPLACE)
    assert replaced.status == OP_OK
    assert (host / "inbox.md").read_bytes() == b""


def test_delete_moves_into_a_hidden_trash(store: Store, tmp_path: Path) -> None:
    ops, _trust = _ops(store)
    host = tmp_path / "data"
    (host / "gone.txt").write_text("keep me", encoding="utf-8")
    removed = ops.delete("/data/gone.txt")
    assert removed.status == OP_OK
    assert "/.trash/" in removed.path
    assert not (host / "gone.txt").exists()
    trash = host / ".trash"
    kept = list(trash.iterdir())
    assert len(kept) == 1
    assert kept[0].read_text(encoding="utf-8") == "keep me"
    tree = FileTree(store)
    names = [entry.name for entry in tree.list_children("/data")]
    assert ".trash" not in names
    tree.set_show_hidden(True)
    shown = [entry.name for entry in tree.list_children("/data")]
    assert ".trash" in shown


def test_untrusted_paths_do_not_write(store: Store, tmp_path: Path) -> None:
    ops = FileOps(store, None, TrustStore())
    host = tmp_path / "data"
    before = (host / "inbox.md").read_text(encoding="utf-8")
    result = ops.rename("/data/inbox.md", "other.md")
    assert result.status == OP_TRUST
    assert "/data/inbox.md" in result.paths
    assert "/data" in result.paths
    assert (host / "inbox.md").read_text(encoding="utf-8") == before
    assert not (host / "other.md").exists()


def test_a_read_only_root_and_a_locked_folder_refuse(
    store: Store, hub: DeviceHub, tmp_path: Path
) -> None:
    hub.backend.include_virtual = True
    hub.discover(1)
    device = next(item for item in hub.list_devices() if item.name == VIRTUAL_NAME)
    hub.pair(device.id, MOCK_CODE)
    hub.connect(device.id)
    ops, trust = _ops(store, hub)
    docs = f"/device/{device.id}/docs"
    trust.trust_path(docs)
    before = len(hub.backend.delivered)
    refused = ops.create_file(docs, "no.txt")
    assert refused.status == OP_READ_ONLY
    sent = [item[1] for item in hub.backend.delivered[before:]]
    assert "write_file" not in sent
    assert "mkdir" not in sent
    host = tmp_path / "data"
    locked = host / "locked"
    locked.mkdir()
    locked.chmod(LOCKED_MODE)
    try:
        blocked = ops.create_file("/data/locked", "no.txt")
    finally:
        locked.chmod(OPEN_MODE)
    assert blocked.status == OP_ERROR
    assert not (locked / "no.txt").exists()


def test_remote_create_rename_copy_and_trash(store: Store, hub: DeviceHub) -> None:
    _phone(hub)
    ops, trust = _ops(store, hub)
    trust.trust_path(HOME)
    made = ops.create_file(HOME, "fresh.txt")
    assert made.status == OP_OK
    assert hub.backend.files["/home/fresh.txt"] == ""
    folder = ops.create_folder(HOME, "box")
    assert folder.status == OP_OK
    renamed = ops.rename(f"{HOME}/note.txt", "letter.txt")
    assert renamed.status == OP_OK
    assert hub.backend.files["/home/letter.txt"] == "hello from the phone"
    assert "/home/note.txt" not in hub.backend.files
    copied = ops.copy(f"{HOME}/letter.txt", f"{HOME}/box")
    assert copied.status == OP_OK
    assert hub.backend.files["/home/box/letter.txt"] == "hello from the phone"
    assert "/home/letter.txt" in hub.backend.files
    body = hub.backend.files["/home/evil.txt"]
    removed = ops.delete(f"{HOME}/evil.txt")
    assert removed.status == OP_OK
    assert "/home/evil.txt" not in hub.backend.files
    trashed = [
        key
        for key in hub.backend.files
        if key.startswith("/home/.trash/") and key.endswith("-evil.txt")
    ]
    assert trashed
    assert hub.backend.files[trashed[0]] == body
    tree = FileTree(store, hub)
    names = [entry.name for entry in tree.list_children(HOME)]
    assert ".trash" not in names


def test_a_device_without_copy_and_an_offline_device(
    store: Store, hub: DeviceHub
) -> None:
    _phone(hub)
    ops, trust = _ops(store, hub)
    trust.trust_path(HOME)
    ops.create_folder(HOME, "box")
    device = hub.device(PHONE)
    device.capabilities = [item for item in device.capabilities if item != CMD_COPY]
    missing = ops.copy(f"{HOME}/note.txt", f"{HOME}/box")
    assert missing.status == OP_UNSUPPORTED
    assert "/home/box/note.txt" not in hub.backend.files
    hub.disconnect(PHONE)
    offline = ops.delete(f"{HOME}/note.txt")
    assert offline.status == OP_OFFLINE
    assert hub.backend.files["/home/note.txt"] == "hello from the phone"


def test_a_rename_moves_the_path_and_an_exact_trust(
    store: Store, tmp_path: Path
) -> None:
    trust = TrustStore()
    trust.trust_file("/data")
    trust.trust_file("/data/inbox.md")
    trust.trust_path("/data/kept")
    ops = FileOps(store, None, trust)
    moved: list[tuple[str, str]] = []
    removed: list[str] = []
    content: list[str] = []
    path_moves().subscribe(lambda old, new: moved.append((old, new)))
    path_removals().subscribe(removed.append)
    file_changes().subscribe(content.append)
    renamed = ops.rename("/data/inbox.md", "letter.md")
    assert renamed.status == OP_OK
    assert moved == [("/data/inbox.md", "/data/letter.md")]
    assert removed == []
    assert content == []
    assert trust.is_trusted("/data/letter.md")
    assert not trust.is_trusted("/data/inbox.md")
    assert trust.is_trusted("/data/kept/note.md")
    host = tmp_path / "data"
    (host / "kept").mkdir()
    (host / "kept" / "note.md").write_text("x", encoding="utf-8")
    copied = ops.copy("/data/letter.md", "/data/kept")
    assert copied.status == OP_OK
    assert moved == [("/data/inbox.md", "/data/letter.md")]
    deleted = ops.delete("/data/letter.md")
    assert deleted.status == OP_OK
    assert removed == ["/data/letter.md"]
    assert content == []
