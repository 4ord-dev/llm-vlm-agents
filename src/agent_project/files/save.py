"""Save a viewer file, and notice when something else writes it.

A save needs the viewer's trust. It does not grant the agent anything.
Local files are replaced atomically and the previous bytes are kept in `.bak`.
A remote file is one companion `write_file`. The companion does not make a `.bak`.
"""

from __future__ import annotations

import hashlib
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from agent_project.consts import BAK_SUFFIX
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import CMD_READ_FILE, CMD_WRITE_FILE
from agent_project.devices.hub import DeviceHub
from agent_project.files.tree import (
    KIND_DEVICE,
    OFFLINE_NOTE,
    FileTree,
    Location,
    notify_parents,
)
from agent_project.files.viewer import READ_OFFSET, TrustStore
from agent_project.mounts import Store, StorePathError, normalize_virtual_path

SAVE_OK = "ok"
SAVE_REFUSED = "refused"
SAVE_CONFLICT = "conflict"
SAVE_ERROR = "error"
REFUSED_UNTRUSTED = "This file is not trusted."
REFUSED_READ_ONLY = "That path is read-only."
CONFLICT_MESSAGE = "The file changed since it was opened."
SAVE_TMP_SUFFIX = ".agentic-save"
UTF8_BOM = b"\xef\xbb\xbf"
NEWLINE_LF = "\n"
NEWLINE_CRLF = "\r\n"
NEWLINE_CR = "\r"
REMOTE_POLL_S = 3
MS_PER_SECOND = 1000
REMOTE_POLL_MS = REMOTE_POLL_S * MS_PER_SECOND
CHANGE_DEBOUNCE_MS = 150


@dataclass(frozen=True)
class FileStamp:
    """What the file looked like when it was loaded. `mtime_ns` is local only."""

    virtual: str
    digest: str
    mtime_ns: int | None
    bom: bool
    newline: str


@dataclass(frozen=True)
class SaveResult:
    """`stamp` is the file after a successful save. Nothing was written otherwise."""

    status: str
    message: str
    stamp: FileStamp | None = None


class FileChanges:
    """Listeners for `file_changed(virtual)`. Cleared between tests."""

    def __init__(self) -> None:
        self._listeners: list[Callable[[str], None]] = []

    def subscribe(self, listener: Callable[[str], None]) -> None:
        self._listeners.append(listener)

    def emit(self, virtual: str) -> None:
        for listener in list(self._listeners):
            listener(virtual)

    def clear(self) -> None:
        self._listeners.clear()


_CHANGES = FileChanges()


def file_changes() -> FileChanges:
    """The process-wide list. Agent writes emit here; a viewer save does not."""
    return _CHANGES


def emit_file_changed(virtual: str) -> None:
    """Tell listeners a virtual path was written by a tool. Bad paths are ignored."""
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError:
        return
    _CHANGES.emit(cleaned)


class PathMoves:
    """Listeners for `path_moved(old, new)`. A rename is not a content write."""

    def __init__(self) -> None:
        self._listeners: list[Callable[[str, str], None]] = []

    def subscribe(self, listener: Callable[[str, str], None]) -> None:
        self._listeners.append(listener)

    def emit(self, old: str, new: str) -> None:
        for listener in list(self._listeners):
            listener(old, new)

    def clear(self) -> None:
        self._listeners.clear()


class PathRemovals:
    """Listeners for a tree delete. The bytes sit in `.trash`; the old path is gone."""

    def __init__(self) -> None:
        self._listeners: list[Callable[[str], None]] = []

    def subscribe(self, listener: Callable[[str], None]) -> None:
        self._listeners.append(listener)

    def emit(self, virtual: str) -> None:
        for listener in list(self._listeners):
            listener(virtual)

    def clear(self) -> None:
        self._listeners.clear()


_MOVES = PathMoves()
_REMOVALS = PathRemovals()


def path_moves() -> PathMoves:
    """The process-wide list for renames and moves."""
    return _MOVES


def path_removals() -> PathRemovals:
    """The process-wide list for deletes from the tree."""
    return _REMOVALS


def emit_path_moved(old: str, new: str) -> None:
    """A path changed name or folder. This does not emit `file_changed`."""
    try:
        previous = normalize_virtual_path(old)
        current = normalize_virtual_path(new)
    except StorePathError:
        return
    if previous == current:
        return
    _MOVES.emit(previous, current)


def emit_path_removed(virtual: str) -> None:
    """The tree deleted `virtual`. Content listeners are not told."""
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError:
        return
    _REMOVALS.emit(cleaned)


class OpenWatch:
    """The open file's baseline. `poll` reads it; remote polls stay on the timer."""

    def __init__(
        self,
        store: Store,
        virtual: str,
        hub: DeviceHub | None = None,
        stamp: FileStamp | None = None,
    ) -> None:
        self.virtual = virtual
        self._store = store
        self._hub = hub
        self.stamp = stamp if stamp is not None else take_stamp(store, hub, virtual)
        self._told = False

    def poll(self) -> bool:
        """True the first time the file differs. A remote poll is one read."""
        if self._told:
            return False
        try:
            current = take_stamp(self._store, self._hub, self.virtual)
        except (StorePathError, OSError, BackendError):
            return False
        if not _differs(self.stamp, current):
            return False
        self._told = True
        emit_file_changed(self.virtual)
        return True

    def adopt(self, stamp: FileStamp) -> None:
        """The viewer loaded or saved this version, so the next change can notify."""
        self.stamp = stamp
        self._told = False


def take_stamp(store: Store, hub: DeviceHub | None, virtual: str) -> FileStamp:
    """Hash the current bytes. A device file has no mtime."""
    cleaned = normalize_virtual_path(virtual)
    tree = FileTree(store, hub)
    location = tree.locate(cleaned)
    if location.kind == KIND_DEVICE:
        text = _read_device(hub, location)
        return _text_stamp(cleaned, text)
    host = Path(location.host)
    return _local_stamp(host, cleaned)


def save_file(
    store: Store,
    hub: DeviceHub | None,
    trust: TrustStore,
    virtual: str,
    text: str,
    stamp: FileStamp,
) -> SaveResult:
    """Write `text` if it is trusted, writable, and still the loaded version."""
    cleaned = normalize_virtual_path(virtual)
    if not trust.is_trusted(cleaned):
        return SaveResult(SAVE_REFUSED, REFUSED_UNTRUSTED)
    tree = FileTree(store, hub)
    location = tree.locate(cleaned)
    if location.kind == KIND_DEVICE:
        return _save_device(hub, tree, location, cleaned, text, stamp)
    return _save_local(Path(location.host), cleaned, text, stamp)


def _save_local(host: Path, virtual: str, text: str, stamp: FileStamp) -> SaveResult:
    if not host.is_file():
        return SaveResult(SAVE_ERROR, CONFLICT_MESSAGE)
    if not os.access(host, os.W_OK) or not os.access(host.parent, os.W_OK):
        return SaveResult(SAVE_REFUSED, REFUSED_READ_ONLY)
    current = _local_stamp(host, virtual)
    if _differs(stamp, current):
        return SaveResult(SAVE_CONFLICT, CONFLICT_MESSAGE)
    prepared = _prepare(text, stamp).encode("utf-8")
    _replace(host.with_name(host.name + BAK_SUFFIX), host.read_bytes())
    _replace(host, prepared)
    notify_parents(virtual)
    return SaveResult(SAVE_OK, "", _local_stamp(host, virtual))


def _save_device(
    hub: DeviceHub | None,
    tree: FileTree,
    location: Location,
    virtual: str,
    text: str,
    stamp: FileStamp,
) -> SaveResult:
    if hub is None:
        return SaveResult(SAVE_ERROR, OFFLINE_NOTE)
    try:
        device = hub.device(location.device_id)
    except BackendError as error:
        return SaveResult(SAVE_ERROR, str(error))
    if not device.online:
        return SaveResult(SAVE_ERROR, OFFLINE_NOTE)
    if _device_read_only(tree, virtual):
        return SaveResult(SAVE_REFUSED, REFUSED_READ_ONLY)
    try:
        current_text = _read_device(hub, location)
    except BackendError as error:
        return SaveResult(SAVE_ERROR, str(error))
    current = _text_stamp(virtual, current_text)
    if _differs(stamp, current):
        return SaveResult(SAVE_CONFLICT, CONFLICT_MESSAGE)
    prepared = _prepare(text, stamp)
    try:
        hub.send(
            location.device_id,
            CMD_WRITE_FILE,
            {"path": location.companion, "text": prepared, "overwrite": True},
        )
    except BackendError as error:
        return SaveResult(SAVE_ERROR, str(error))
    return SaveResult(SAVE_OK, "", _text_stamp(virtual, prepared))


def _device_read_only(tree: FileTree, virtual: str) -> bool:
    for root in tree.list_roots():
        if root.kind != KIND_DEVICE or not root.online or not root.read_only:
            continue
        if virtual == root.virtual or virtual.startswith(f"{root.virtual}/"):
            return True
    return False


def _read_device(hub: DeviceHub | None, location: Location) -> str:
    if hub is None:
        raise BackendError(OFFLINE_NOTE)
    reply = hub.send(
        location.device_id,
        CMD_READ_FILE,
        {"path": location.companion, "offset": READ_OFFSET},
    )
    text = reply.get("text") if isinstance(reply, dict) else None
    if not isinstance(text, str):
        raise BackendError(OFFLINE_NOTE)
    return text


def _local_stamp(host: Path, virtual: str) -> FileStamp:
    raw = host.read_bytes()
    bom, newline = _marks(raw)
    return FileStamp(virtual, _digest(raw), host.stat().st_mtime_ns, bom, newline)


def _text_stamp(virtual: str, text: str) -> FileStamp:
    raw = text.encode("utf-8")
    bom, newline = _marks(raw)
    return FileStamp(virtual, _digest(raw), None, bom, newline)


def _differs(loaded: FileStamp, current: FileStamp) -> bool:
    if loaded.digest != current.digest:
        return True
    if loaded.mtime_ns is None or current.mtime_ns is None:
        return False
    return loaded.mtime_ns != current.mtime_ns


def _marks(raw: bytes) -> tuple[bool, str]:
    bom = raw.startswith(UTF8_BOM)
    payload = raw[len(UTF8_BOM) :] if bom else raw
    try:
        text = payload.decode("utf-8")
    except UnicodeDecodeError:
        return bom, NEWLINE_LF
    return bom, _newline(text)


def _newline(text: str) -> str:
    if NEWLINE_CRLF in text:
        return NEWLINE_CRLF
    if NEWLINE_CR in text:
        return NEWLINE_CR
    return NEWLINE_LF


def _prepare(text: str, stamp: FileStamp) -> str:
    body = text.replace(NEWLINE_CRLF, NEWLINE_LF).replace(NEWLINE_CR, NEWLINE_LF)
    if stamp.newline != NEWLINE_LF:
        body = body.replace(NEWLINE_LF, stamp.newline)
    if stamp.bom:
        return f"\ufeff{body}"
    return body


def _digest(raw: bytes) -> str:
    return hashlib.sha256(raw).hexdigest()


def _replace(path: Path, data: bytes) -> None:
    temporary = path.with_name(f"{path.name}{SAVE_TMP_SUFFIX}")
    try:
        temporary.write_bytes(data)
        os.replace(temporary, path)
    finally:
        if temporary.exists():
            temporary.unlink()
