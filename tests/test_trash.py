"""Move to /trash, permanent delete, and the one-time .trash migration."""

from __future__ import annotations

import json
from pathlib import Path

from agent_project.consts import DELETE_PERMANENT, TRASH_INFO_NAME
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.ops import (
    OP_CANCELLED,
    OP_DENIED,
    OP_INVALID,
    OP_OK,
    OP_TRUST,
    FileOps,
)
from agent_project.files.trash import migrate_legacy_trash, set_migration_finished
from agent_project.files.tree import FileTree, folder_changes
from agent_project.files.viewer import TrustStore
from agent_project.mounts import Mount, Store
from agent_project.scope import RuntimeScope

PHONE = "dev-1"
HOME = "/device/dev-1/home"
OUTSIDE = "keep-me"


def _ops(store: Store, hub: DeviceHub | None = None) -> FileOps:
    trust = TrustStore()
    trust.trust_path("/data")
    trust.trust_path("/notes")
    trust.trust_path("/trash")
    return FileOps(store, hub, trust)


def _scope(root: Path, name: str) -> RuntimeScope:
    root.mkdir(parents=True, exist_ok=True)
    return RuntimeScope(
        title=name,
        is_workspace=True,
        workspace_name=name,
        workspace_dir=root,
        config_root=root,
        management_root=root,
    )


def test_trash_moves_a_file_and_a_folder_and_keeps_a_sidecar(
    store: Store, tmp_path: Path
) -> None:
    ops = _ops(store)
    host = tmp_path / "data"
    (host / "note.txt").write_text("hello", encoding="utf-8")
    folder = host / "docs"
    folder.mkdir()
    (folder / "a.txt").write_text("inside", encoding="utf-8")
    (tmp_path / "notes" / "note.txt").write_text("other", encoding="utf-8")
    seen: list[str] = []
    folder_changes().subscribe(seen.append)
    moved = ops.trash("/data/note.txt")
    assert moved.status == OP_OK
    assert moved.path == "/trash/note.txt"
    assert not (host / "note.txt").exists()
    trash = tmp_path / "trash"
    assert (trash / "note.txt").read_text(encoding="utf-8") == "hello"
    info = json.loads((trash / TRASH_INFO_NAME / "note.txt.json").read_text())
    assert info["original"] == "/data/note.txt"
    assert info["trashed_at"]
    clash = ops.trash("/notes/note.txt")
    assert clash.path == "/trash/note (2).txt"
    assert (trash / "note (2).txt").read_text(encoding="utf-8") == "other"
    packed = ops.trash("/data/docs")
    assert packed.status == OP_OK
    assert (trash / "docs" / "a.txt").read_text(encoding="utf-8") == "inside"
    assert "/data" in seen
    assert "/trash" in seen
    names = {entry.name for entry in FileTree(store).list_children("/trash")}
    assert TRASH_INFO_NAME not in names
    assert "note.txt" in names


def test_permanent_delete_and_trash_rules(store: Store, tmp_path: Path) -> None:
    ops = _ops(store)
    host = tmp_path / "data"
    (host / "gone.txt").write_text("x", encoding="utf-8")
    secret = host / ".ssh"
    secret.mkdir()
    (secret / "id").write_text("no", encoding="utf-8")
    assert ops.trash("/data/.ssh/id").status == OP_DENIED
    assert (secret / "id").is_file()
    removed = ops.delete("/data/gone.txt")
    assert removed.status == DELETE_PERMANENT
    assert not (host / "gone.txt").exists()
    assert ops.create_file("/trash", "fresh.txt").status == OP_INVALID
    assert ops.create_folder("/trash", "box").status == OP_INVALID
    assert ops.trash("/trash").status == OP_INVALID
    assert ops.delete("/trash").status == OP_INVALID
    assert ops.rename("/trash", "bin").status == OP_INVALID
    parked = ops.trash("/data/inbox.md")
    assert parked.status == OP_OK
    again = ops.trash(parked.path)
    assert again.status == OP_INVALID
    assert (tmp_path / "trash" / "inbox.md").is_file()
    wiped = ops.delete("/trash/inbox.md")
    assert wiped.status == DELETE_PERMANENT
    assert not (tmp_path / "trash" / "inbox.md").exists()


def test_untrusted_trash_and_delete_leave_the_bytes(
    store: Store, tmp_path: Path
) -> None:
    ops = FileOps(store, None, TrustStore())
    host = tmp_path / "data"
    (host / "keep.txt").write_text("stay", encoding="utf-8")
    refused = ops.trash("/data/keep.txt")
    assert refused.status == OP_TRUST
    denied = ops.delete("/data/keep.txt")
    assert denied.status == OP_TRUST
    assert (host / "keep.txt").read_text(encoding="utf-8") == "stay"


def test_empty_trash_counts_items_and_does_not_follow_links(
    store: Store, tmp_path: Path
) -> None:
    ops = _ops(store)
    host = tmp_path / "data"
    (host / "a.txt").write_text("a", encoding="utf-8")
    (host / "b.txt").write_text("b", encoding="utf-8")
    ops.trash("/data/a.txt")
    ops.trash("/data/b.txt")
    outside = tmp_path / OUTSIDE
    outside.write_text("safe", encoding="utf-8")
    link = tmp_path / "trash" / "link"
    link.symlink_to(outside)
    emptied = ops.empty_trash()
    assert emptied.status == DELETE_PERMANENT
    assert emptied.count == 3
    assert list(tmp_path.joinpath("trash").iterdir()) == []
    assert outside.read_text(encoding="utf-8") == "safe"


def test_a_device_file_is_copied_then_removed(
    store: Store, tmp_path: Path
) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        ops = _ops(store, hub)
        ops._trust.trust_path(HOME)
        body = hub.backend.files["/home/note.txt"]
        calls = {"n": 0}

        def stop() -> bool:
            calls["n"] += 1
            return calls["n"] > 1

        cancelled = ops.trash(f"{HOME}/note.txt", stop)
        assert cancelled.status == OP_CANCELLED
        assert hub.backend.files["/home/note.txt"] == body
        assert not (tmp_path / "trash" / "note.txt").exists()
        moved = ops.trash(f"{HOME}/evil.txt")
        assert moved.status == OP_OK
        assert moved.path == "/trash/evil.txt"
        assert "/home/evil.txt" not in hub.backend.files
        assert (tmp_path / "trash" / "evil.txt").is_file()
    finally:
        hub.close()


def test_workspaces_keep_separate_trash(tmp_path: Path) -> None:
    one = _scope(tmp_path / "one", "One")
    two = _scope(tmp_path / "two", "Two")
    store_one = one.store()
    store_two = two.store()
    (store_one.resolve("/data")[1] / "a.txt").write_text("A", encoding="utf-8")
    (store_two.resolve("/data")[1] / "a.txt").write_text("B", encoding="utf-8")
    _ops(store_one).trash("/data/a.txt")
    _ops(store_two).trash("/data/a.txt")
    assert store_one.resolve("/trash/a.txt")[1].read_text(encoding="utf-8") == "A"
    assert store_two.resolve("/trash/a.txt")[1].read_text(encoding="utf-8") == "B"
    assert store_one.resolve("/trash")[1] != store_two.resolve("/trash")[1]


def test_legacy_trash_migrates_once_and_then_shows(
    tmp_path: Path,
) -> None:
    set_migration_finished(False)
    root = tmp_path / "ws"
    data = root / "data"
    notes = root / "notes"
    (data / ".trash").mkdir(parents=True)
    (notes / ".trash").mkdir(parents=True)
    (data / ".trash" / "old.txt").write_text("from data", encoding="utf-8")
    (notes / ".trash" / "old.txt").write_text("from notes", encoding="utf-8")
    desk = tmp_path / "desk"
    desk.mkdir()
    (desk / ".trash").mkdir()
    (desk / ".trash" / "extra.txt").write_text("extra", encoding="utf-8")
    scope = _scope(root, "Desk")
    scope.extra_mounts = [Mount("/desk", desk)]
    bare = Store(
        [
            Mount("/data", data),
            Mount("/notes", notes),
            Mount("/trash", root / "trash"),
        ]
    )
    (root / "trash").mkdir()
    tree = FileTree(bare)
    assert ".trash" not in {entry.name for entry in tree.list_children("/data")}
    store = scope.store()
    trash = store.resolve("/trash")[1]
    names = {item.name for item in trash.iterdir() if item.name != TRASH_INFO_NAME}
    assert "old.txt" in names
    assert "old (2).txt" in names
    assert "extra.txt" in names
    assert not (data / ".trash").exists()
    assert not (notes / ".trash").exists()
    assert not (desk / ".trash").exists()
    assert migrate_legacy_trash(store) == 0
    (data / ".trash").mkdir()
    (data / ".trash" / "left.txt").write_text("left", encoding="utf-8")
    shown = {entry.name for entry in FileTree(store).list_children("/data")}
    assert ".trash" in shown
