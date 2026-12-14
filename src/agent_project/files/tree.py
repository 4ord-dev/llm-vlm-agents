"""One level of the virtual paths the agent can already open.

Local rows come from the mount table. Device rows come from the companion
list_dir read. A loaded folder is listed again when `folder_changed` fires.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from agent_project.consts import (
    LEGACY_TRASH_NAME,
    POSTER_SUFFIX,
    TRASH_INFO_NAME,
    TRASH_LABEL,
    TRASH_MOUNT_VIRTUAL,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import CMD_LIST_DIR, CMD_LIST_PATHS
from agent_project.devices.hub import DeviceHub
from agent_project.devices.models import Device
from agent_project.devices.namespace import (
    KIND_COMPANION,
    interpret_device_path,
    show_path,
)
from agent_project.files.trash import migration_finished
from agent_project.mounts import (
    Store,
    StorePathError,
    is_reserved_mount,
    normalize_virtual_path,
)

KIND_LOCAL = "local"
KIND_DEVICE = "device"
OFFLINE_NOTE = "Offline"
PATH_DENIED = "That path is denied."
NOT_A_FOLDER = "That path is not a directory."
NOT_MOUNTED = "That path is not on a mounted store."
_DEVICE_HEAD = "device"
_FOLDER_RANK = 0
_FILE_RANK = 1
# Same names the companion hides. Keep them together with that list.
DENY_PATHS = (".ssh", ".gnupg", ".aws", ".env", "Library/Keychains")
DS_STORE_NAME = ".ds_store"
BACKUP_SUFFIX = ".bak"
TRASH_NAME = LEGACY_TRASH_NAME


@dataclass(frozen=True)
class Root:
    """A top-level group. `label` is the virtual path the panel shows."""

    virtual: str
    label: str
    kind: str
    online: bool
    read_only: bool
    note: str = ""


@dataclass(frozen=True)
class Entry:
    """One child. `size` and `mtime` are absent when the source has neither."""

    name: str
    virtual: str
    is_dir: bool
    size: int | None
    mtime: float | None


@dataclass(frozen=True)
class FolderDiff:
    """Virtual paths added or removed the last time a loaded folder was read."""

    folder: str
    added: tuple[str, ...]
    removed: tuple[str, ...]


@dataclass(frozen=True)
class Location:
    """Where a virtual path really is. `host` stays inside the app."""

    kind: str
    host: str
    device_id: str
    companion: str


def _entry_key(entry: Entry) -> tuple[int, str]:
    rank = _FOLDER_RANK if entry.is_dir else _FILE_RANK
    return (rank, entry.name.casefold())


def _parts(virtual: str) -> list[str]:
    return [part for part in virtual.split("/") if part]


def _denied(parts: list[str]) -> bool:
    folded = [part.casefold() for part in parts]
    for entry in DENY_PATHS:
        raw = entry.replace("\\", "/").split("/")
        needle = [part.casefold() for part in raw if part]
        if not needle:
            continue
        width = len(needle)
        for start in range(len(folded) - width + 1):
            if folded[start : start + width] == needle:
                return True
    return False


def _denied_path(virtual: str) -> bool:
    return _denied(_parts(virtual))


def is_denied_path(virtual: str) -> bool:
    """True when this virtual path is on the companion deny list."""
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError:
        return False
    return _denied_path(cleaned)


def moved_path(path: str, old: str, new: str) -> str | None:
    """Where `path` goes when `old` is renamed or moved to `new`.

    A path outside `old` is left alone. The caller keeps prefix trusts as they are.
    """
    try:
        path = normalize_virtual_path(path)
        old = normalize_virtual_path(old)
        new = normalize_virtual_path(new)
    except StorePathError:
        return None
    if path == old:
        return new
    head = f"{old}/"
    if path.startswith(head):
        return f"{new}/{path[len(head):]}"
    return None


def parent_virtual(virtual: str) -> str:
    """The folder that contains this path. A root's parent is `/`."""
    cleaned = normalize_virtual_path(virtual)
    parent, _slash, name = cleaned.rpartition("/")
    if not name:
        return cleaned
    return parent or "/"


class FolderChanges:
    """Listeners for `folder_changed(folder)`. Cleared between tests."""

    def __init__(self) -> None:
        self._listeners: list[Callable[[str], None]] = []

    def subscribe(self, listener: Callable[[str], None]) -> None:
        self._listeners.append(listener)

    def emit(self, folder: str) -> None:
        for listener in list(self._listeners):
            listener(folder)

    def clear(self) -> None:
        self._listeners.clear()


_FOLDERS = FolderChanges()


def folder_changes() -> FolderChanges:
    """The process-wide list. File tools emit here after a real change."""
    return _FOLDERS


def emit_folder_changed(folder: str) -> None:
    """Tell loaded trees to read this folder again. A bad path is ignored."""
    try:
        cleaned = normalize_virtual_path(folder)
    except StorePathError:
        return
    _FOLDERS.emit(cleaned)


def notify_parents(*paths: str) -> None:
    """A created, deleted, or moved file changes the folder that holds it."""
    sent: list[str] = []
    for path in paths:
        try:
            folder = parent_virtual(path)
        except StorePathError:
            continue
        if folder in sent:
            continue
        sent.append(folder)
        emit_folder_changed(folder)


class FileTree:
    """Roots and one level of children. Device reads do not ask for a grant."""

    def __init__(self, store: Store, hub: DeviceHub | None = None) -> None:
        self._store = store
        self._hub = hub
        self._loaded: dict[str, list[Entry]] = {}
        self._show_hidden = False
        folder_changes().subscribe(self._on_folder_changed)

    def list_roots(self) -> list[Root]:
        """Local mounts first, then each companion folder the device published."""
        mounts = self._store.iter_mounts()
        roots = [self._local_root(mount.virtual_root) for mount in mounts]
        roots = [root for root in roots if not is_reserved_mount(root.virtual)]
        roots.extend(self._device_roots())
        return roots

    def list_children(self, virtual: str) -> list[Entry]:
        """The next level only. `..` and a denied path are rejected."""
        cleaned = normalize_virtual_path(virtual)
        entries = self._children_of(cleaned)
        self._loaded[cleaned] = entries
        return entries

    def loaded(self, virtual: str) -> list[Entry]:
        """The last listing of a folder this tree has opened. Empty if never opened."""
        cleaned = normalize_virtual_path(virtual)
        return list(self._loaded.get(cleaned, []))

    def refresh(self, folder: str) -> FolderDiff:
        """Re-list one loaded folder. A folder that was never opened stays unread."""
        cleaned = normalize_virtual_path(folder)
        if cleaned not in self._loaded:
            return FolderDiff(cleaned, (), ())
        previous = {entry.virtual for entry in self._loaded[cleaned]}
        try:
            entries = self._children_of(cleaned)
        except (StorePathError, OSError):
            entries = []
        self._loaded[cleaned] = entries
        current = {entry.virtual for entry in entries}
        added = tuple(path for path in current if path not in previous)
        removed = tuple(path for path in previous if path not in current)
        return FolderDiff(cleaned, added, removed)

    def refresh_all(self) -> None:
        """Re-list every folder this tree has already opened."""
        for folder in list(self._loaded):
            self.refresh(folder)

    def set_show_hidden(self, show: bool) -> None:
        """Backups and .DS_Store stay hidden until this is on."""
        self._show_hidden = show
        self.refresh_all()

    def _children_of(self, cleaned: str) -> list[Entry]:
        if _denied_path(cleaned):
            raise StorePathError(PATH_DENIED)
        if self._on_device(cleaned):
            return self._device_children(cleaned)
        return self._local_children(cleaned)

    def _on_folder_changed(self, folder: str) -> None:
        try:
            cleaned = normalize_virtual_path(folder)
        except StorePathError:
            return
        if cleaned not in self._loaded:
            return
        try:
            self.refresh(cleaned)
        except (StorePathError, OSError):
            return

    def _clutter(self, name: str) -> bool:
        folded = name.casefold()
        if folded == TRASH_INFO_NAME.casefold():
            return True
        if self._show_hidden:
            return False
        hide_legacy = not migration_finished()
        return (
            folded == DS_STORE_NAME
            or (hide_legacy and folded == TRASH_NAME)
            or folded.endswith(BACKUP_SUFFIX)
            or folded.endswith(POSTER_SUFFIX)
        )

    def locate(self, virtual: str) -> Location:
        """Local host path, or device id plus the companion path. Not for logs."""
        cleaned = normalize_virtual_path(virtual)
        if _denied_path(cleaned):
            raise StorePathError(PATH_DENIED)
        if self._on_device(cleaned):
            device = self._device_for(cleaned)
            view = interpret_device_path(cleaned, device.id, device.name)
            if view.kind != KIND_COMPANION:
                raise StorePathError(view.message or NOT_A_FOLDER)
            if _denied_path(view.companion):
                raise StorePathError(PATH_DENIED)
            return Location(KIND_DEVICE, "", device.id, view.companion)
        _virtual, host = self._store.resolve(cleaned)
        return Location(KIND_LOCAL, str(host), "", "")

    def _local_root(self, virtual: str) -> Root:
        label = TRASH_LABEL if virtual == TRASH_MOUNT_VIRTUAL else virtual
        return Root(virtual, label, KIND_LOCAL, True, False, "")

    def _local_children(self, virtual: str) -> list[Entry]:
        cleaned, host = self._store.resolve(virtual)
        if not host.is_dir():
            raise StorePathError(NOT_A_FOLDER)
        mount = self._store.mount_for(cleaned)
        try:
            children = list(host.iterdir())
        except OSError:
            return []
        entries: list[Entry] = []
        for child in children:
            entry = self._local_entry(cleaned, mount.host_root, child)
            if entry is not None:
                entries.append(entry)
        entries.sort(key=_entry_key)
        return entries

    def _local_entry(self, parent: str, root: Path, child: Path) -> Entry | None:
        if _denied(_parts(parent) + [child.name]) or self._clutter(child.name):
            return None
        try:
            resolved = child.resolve()
        except OSError:
            return None
        if not resolved.is_relative_to(root):
            return None
        mount = self._store.mount_for(parent)
        if self._store.is_hidden(resolved, mount):
            return None
        is_dir = child.is_dir()
        size: int | None = None
        mtime: float | None = None
        try:
            info = child.stat()
            mtime = info.st_mtime
            if not is_dir:
                size = info.st_size
        except OSError:
            return None
        virtual = f"{parent.rstrip('/')}/{child.name}"
        return Entry(child.name, virtual, is_dir, size, mtime)

    def _device_roots(self) -> list[Root]:
        if self._hub is None:
            return []
        roots: list[Root] = []
        for device in self._hub.list_devices():
            if not device.paired:
                continue
            roots.extend(self._roots_of(device))
        roots.sort(key=lambda root: root.virtual.casefold())
        return roots

    def _roots_of(self, device: Device) -> list[Root]:
        if not device.online:
            return [self._offline(device.id)]
        try:
            reply = self._hub.send(device.id, CMD_LIST_PATHS, {}) if self._hub else {}
        except BackendError:
            return [self._offline(device.id)]
        paths = reply.get("paths") if isinstance(reply, dict) else None
        if not isinstance(paths, list) or not paths:
            return [self._offline(device.id)]
        roots: list[Root] = []
        for item in paths:
            root = self._path_root(device.id, item)
            if root is not None:
                roots.append(root)
        return roots or [self._offline(device.id)]

    def _path_root(self, device_id: str, item: object) -> Root | None:
        if not isinstance(item, dict):
            return None
        companion = str(item.get("path", ""))
        if not companion.startswith("/") or _denied_path(companion):
            return None
        virtual = show_path(device_id, companion)
        return Root(
            virtual,
            virtual,
            KIND_DEVICE,
            True,
            bool(item.get("read_only")),
            "",
        )

    def _offline(self, device_id: str) -> Root:
        virtual = show_path(device_id, "/")
        return Root(virtual, virtual, KIND_DEVICE, False, True, OFFLINE_NOTE)

    def _device_children(self, virtual: str) -> list[Entry]:
        device = self._device_for(virtual)
        if not device.online or self._hub is None:
            return []
        view = interpret_device_path(virtual, device.id, device.name)
        if view.kind != KIND_COMPANION:
            return []
        if _denied_path(view.companion):
            raise StorePathError(PATH_DENIED)
        try:
            reply = self._hub.send(device.id, CMD_LIST_DIR, {"path": view.companion})
        except BackendError:
            return []
        raw = reply.get("entries") if isinstance(reply, dict) else None
        if not isinstance(raw, list):
            return []
        entries: list[Entry] = []
        for item in raw:
            entry = self._device_entry(virtual, item)
            if entry is not None:
                entries.append(entry)
        entries.sort(key=_entry_key)
        return entries

    def _device_entry(self, parent: str, item: object) -> Entry | None:
        name, is_dir, size, mtime = _read_item(item)
        if not name or "/" in name or name in (".", ".."):
            return None
        if _denied(_parts(parent) + [name]) or self._clutter(name):
            return None
        virtual = f"{parent.rstrip('/')}/{name}"
        return Entry(name, virtual, is_dir, size, mtime)

    def _device_for(self, virtual: str) -> Device:
        if self._hub is None:
            raise StorePathError(NOT_MOUNTED)
        parts = _parts(virtual)
        if len(parts) < 2 or parts[0].casefold() != _DEVICE_HEAD:
            raise StorePathError(NOT_MOUNTED)
        try:
            return self._hub.device(parts[1])
        except BackendError as error:
            raise StorePathError(str(error)) from error

    def _on_device(self, virtual: str) -> bool:
        parts = _parts(virtual)
        return bool(parts) and parts[0].casefold() == _DEVICE_HEAD


def _read_item(item: object) -> tuple[str, bool, int | None, float | None]:
    if isinstance(item, str):
        name = item.rstrip("/")
        return name, item.endswith("/"), None, None
    if not isinstance(item, dict):
        return "", False, None, None
    raw_name = str(item.get("name") or "")
    kind = str(item.get("kind", ""))
    is_dir = bool(item.get("is_dir")) or kind == "dir" or raw_name.endswith("/")
    size = item.get("size")
    mtime = item.get("mtime")
    return (
        raw_name.rstrip("/"),
        is_dir,
        size if isinstance(size, int) else None,
        float(mtime) if isinstance(mtime, (int, float)) else None,
    )
