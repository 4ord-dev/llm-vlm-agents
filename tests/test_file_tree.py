"""Virtual file tree: mounts, the deny list, and a fake companion list_dir."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.tree import (
    KIND_DEVICE,
    KIND_LOCAL,
    OFFLINE_NOTE,
    FileTree,
)
from agent_project.mounts import Mount, Store, StorePathError

PHONE = "dev-1"
HOME = "/device/dev-1/home"


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


def test_local_roots_and_folders_first(store: Store, tmp_path: Path) -> None:
    host = tmp_path / "data"
    (host / "Zebra").mkdir()
    (host / "docs").mkdir()
    (host / "apple.txt").write_text("a", encoding="utf-8")
    (host / "Banana.txt").write_text("b", encoding="utf-8")
    tree = FileTree(store)
    roots = tree.list_roots()
    assert [root.virtual for root in roots] == ["/data", "/notes", "/trash"]
    assert roots[-1].label == "Trash"
    assert all(root.kind == KIND_LOCAL and root.online for root in roots)
    names = [entry.name for entry in tree.list_children("/data")]
    assert names[:2] == ["docs", "Zebra"]
    assert names[2:] == ["apple.txt", "Banana.txt", "inbox.md", "screen.png"]
    located = tree.locate("/data/apple.txt")
    assert located.kind == KIND_LOCAL
    assert located.host.endswith("apple.txt")
    assert located.device_id == ""


def test_deny_list_and_agentic_are_absent(store: Store, tmp_path: Path) -> None:
    host = tmp_path / "data"
    (host / ".ssh").mkdir()
    (host / ".env").write_text("secret", encoding="utf-8")
    (host / ".gnupg").mkdir()
    (host / ".aws").mkdir()
    library = host / "Library"
    (library / "Keychains").mkdir(parents=True)
    (library / "ok.txt").write_text("yes", encoding="utf-8")
    tree = FileTree(store)
    names = {entry.name for entry in tree.list_children("/data")}
    assert ".ssh" not in names
    assert ".env" not in names
    assert ".gnupg" not in names
    assert ".aws" not in names
    library_names = {entry.name for entry in tree.list_children("/data/Library")}
    assert library_names == {"ok.txt"}
    with pytest.raises(StorePathError):
        tree.list_children("/data/.ssh")


def test_hidden_root_is_omitted(tmp_path: Path) -> None:
    home = tmp_path / "home"
    secret = home / ".agentic"
    secret.mkdir(parents=True)
    (home / "visible.txt").write_text("yes", encoding="utf-8")
    tree = FileTree(Store([Mount("/desk", home)], hidden_roots=[secret]))
    names = {entry.name for entry in tree.list_children("/desk")}
    assert "visible.txt" in names
    assert ".agentic" not in names
    with pytest.raises(StorePathError):
        tree.list_children("/desk/.agentic")


def test_parent_and_symlink_escape_are_rejected(store: Store, tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("no", encoding="utf-8")
    (tmp_path / "data" / "link").symlink_to(outside)
    tree = FileTree(store)
    with pytest.raises(StorePathError):
        tree.list_children("/data/../outside")
    with pytest.raises(StorePathError):
        tree.locate("/data/foo/../../etc")
    names = {entry.name for entry in tree.list_children("/data")}
    assert "link" not in names
    assert "secret.txt" not in names
    with pytest.raises(StorePathError):
        tree.list_children("/data/link")


def test_device_home_lists_through_list_dir(store: Store, hub: DeviceHub) -> None:
    backend = hub.backend
    backend.files["/home/.env"] = "secret"
    backend.files["/home/.ssh"] = "secret"
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    tree = FileTree(store, hub)
    device_roots = [root for root in tree.list_roots() if root.kind == KIND_DEVICE]
    assert [root.virtual for root in device_roots] == [HOME]
    assert device_roots[0].online is True
    assert device_roots[0].read_only is False
    names = [entry.name for entry in tree.list_children(HOME)]
    assert names == ["evil.txt", "note.txt"]
    located = tree.locate(f"{HOME}/note.txt")
    assert located.kind == KIND_DEVICE
    assert located.device_id == PHONE
    assert located.companion == "/home/note.txt"
    assert located.host == ""
    sent = [item for item in backend.delivered if item[1] == "list_dir"]
    assert sent[-1][2] == {"path": "/home"}


def test_offline_device_is_a_root_and_does_not_ask(
    store: Store, hub: DeviceHub
) -> None:
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    hub.disconnect(PHONE)
    before = len(hub.backend.delivered)
    tree = FileTree(store, hub)
    offline = [root for root in tree.list_roots() if root.kind == KIND_DEVICE]
    assert len(offline) == 1
    assert offline[0].online is False
    assert offline[0].note == OFFLINE_NOTE
    assert offline[0].virtual == "/device/dev-1"
    assert tree.list_children(offline[0].virtual) == []
    assert len(hub.backend.delivered) == before
