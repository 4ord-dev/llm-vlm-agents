"""Open file buffers. A modified one stays until it is saved or reverted.

The order of unsaved paths is the user's, for this session only.
"""

from __future__ import annotations

import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from agent_project.attachments import import_host_file
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import CMD_READ_FILE
from agent_project.devices.hub import DeviceHub
from agent_project.files.save import NEWLINE_LF, FileStamp
from agent_project.files.tree import (
    KIND_DEVICE,
    OFFLINE_NOTE,
    FileTree,
    Location,
    moved_path,
)
from agent_project.files.viewer import MODE_READING, READ_OFFSET
from agent_project.mounts import Store, StorePathError, normalize_virtual_path
from agent_project.scope import RuntimeScope


@dataclass
class Buffer:
    """One open file. `loaded` is the text it had when it was first remembered."""

    virtual: str
    loaded: str
    current: str
    modified: bool
    digest: str
    mtime_ns: int | None
    mode: str
    bom: bool
    newline: str
    deleted: bool = False


class UnsavedFiles:
    """Buffers keyed by virtual path. Opening another file does not drop one."""

    def __init__(self) -> None:
        self._buffers: dict[str, Buffer] = {}
        self._order: list[str] = []

    def remember(
        self,
        virtual: str,
        loaded: str,
        digest: str,
        mtime_ns: int | None,
        mode: str = MODE_READING,
        bom: bool = False,
        newline: str = NEWLINE_LF,
    ) -> Buffer:
        """Start remembering a file. A buffer that is already here is kept."""
        cleaned = normalize_virtual_path(virtual)
        existing = self._buffers.get(cleaned)
        if existing is not None:
            return existing
        buffer = Buffer(
            cleaned, loaded, loaded, False, digest, mtime_ns, mode, bom, newline
        )
        self._buffers[cleaned] = buffer
        return buffer

    def stamp_of(self, virtual: str) -> FileStamp:
        """The loaded version, so a later save can spot a conflict."""
        buffer = self._require(virtual)
        return FileStamp(
            buffer.virtual,
            buffer.digest,
            buffer.mtime_ns,
            buffer.bom,
            buffer.newline,
        )

    def update(self, virtual: str, current: str, mode: str) -> Buffer:
        """Store the editor text. Matching the loaded text leaves the unsaved list."""
        buffer = self._require(virtual)
        buffer.current = current
        buffer.mode = mode
        buffer.modified = current != buffer.loaded
        self._sync(buffer)
        return buffer

    def note_saved(self, virtual: str, digest: str, mtime_ns: int | None) -> None:
        """The editor text is now what's on disk."""
        buffer = self._buffers.get(normalize_virtual_path(virtual))
        if buffer is None:
            return
        buffer.loaded = buffer.current
        buffer.digest = digest
        buffer.mtime_ns = mtime_ns
        buffer.modified = False
        self._order = [item for item in self._order if item != buffer.virtual]

    def revert(self, virtual: str) -> str:
        """Put the loaded text back and drop the file from the unsaved list."""
        buffer = self._require(virtual)
        buffer.current = buffer.loaded
        buffer.modified = False
        self._order = [item for item in self._order if item != buffer.virtual]
        return buffer.current

    def unsaved(self) -> list[str]:
        """Modified paths, in the order the user last arranged."""
        return list(self._order)

    def reorder(self, virtuals: list[str]) -> None:
        """Arrange the unsaved list. Unknown paths are skipped; missing ones stay."""
        wanted: list[str] = []
        for virtual in virtuals:
            cleaned = normalize_virtual_path(virtual)
            if cleaned in self._order and cleaned not in wanted:
                wanted.append(cleaned)
        for virtual in self._order:
            if virtual not in wanted:
                wanted.append(virtual)
        self._order = wanted

    def retarget(self, old: str, new: str) -> None:
        """Point buffers under `old` at `new`. The text and the loaded stamp stay."""
        planned: list[tuple[str, str]] = []
        for path in list(self._buffers):
            shifted = moved_path(path, old, new)
            if shifted is None or shifted == path or shifted in self._buffers:
                continue
            planned.append((path, shifted))
        for path, shifted in planned:
            buffer = self._buffers.pop(path)
            buffer.virtual = shifted
            self._buffers[shifted] = buffer
            self._order = [shifted if item == path else item for item in self._order]

    def mark_deleted(self, virtual: str) -> None:
        """A tree delete. Modified buffers stay and are marked. Clean ones go."""
        for path in self._covered(virtual):
            buffer = self._buffers.get(path)
            if buffer is None:
                continue
            if not buffer.modified:
                self._drop(path)
                continue
            buffer.deleted = True

    def is_deleted(self, virtual: str) -> bool:
        """True when this buffer was deleted from the tree and still has edits."""
        buffer = self.get(virtual)
        return buffer is not None and buffer.deleted

    def get(self, virtual: str) -> Buffer | None:
        try:
            cleaned = normalize_virtual_path(virtual)
        except StorePathError:
            return None
        return self._buffers.get(cleaned)

    def _require(self, virtual: str) -> Buffer:
        buffer = self.get(virtual)
        if buffer is None:
            raise StorePathError("That file is not open.")
        return buffer

    def _covered(self, virtual: str) -> list[str]:
        try:
            root = normalize_virtual_path(virtual)
        except StorePathError:
            return []
        head = f"{root}/"
        return [
            path for path in self._buffers if path == root or path.startswith(head)
        ]

    def _drop(self, virtual: str) -> None:
        self._buffers.pop(virtual, None)
        self._order = [item for item in self._order if item != virtual]

    def _sync(self, buffer: Buffer) -> None:
        if buffer.modified and buffer.virtual not in self._order:
            self._order.append(buffer.virtual)
            return
        if not buffer.modified:
            self._order = [item for item in self._order if item != buffer.virtual]


def attach_for_chat(
    scope: RuntimeScope,
    store: Store,
    hub: DeviceHub | None,
    files: UnsavedFiles,
    virtual: str,
) -> str:
    """Copy a file into /data/attachments. Unsaved edits win over the disk."""
    cleaned = normalize_virtual_path(virtual)
    buffer = files.get(cleaned)
    if buffer is not None and buffer.modified:
        return _attach_text(scope, cleaned, buffer.current)
    location = FileTree(store, hub).locate(cleaned)
    if location.kind == KIND_DEVICE:
        return _attach_text(scope, cleaned, _device_text(hub, location))
    return import_host_file(scope, Path(location.host))


def _attach_text(scope: RuntimeScope, virtual: str, text: str) -> str:
    suffix = Path(virtual).suffix.lower()
    handle, name = tempfile.mkstemp(suffix=suffix)
    os.close(handle)
    path = Path(name)
    try:
        path.write_text(text, encoding="utf-8")
        return import_host_file(scope, path)
    finally:
        path.unlink(missing_ok=True)


def _device_text(hub: DeviceHub | None, location: Location) -> str:
    if hub is None:
        raise StorePathError(OFFLINE_NOTE)
    try:
        reply = hub.send(
            location.device_id,
            CMD_READ_FILE,
            {"path": location.companion, "offset": READ_OFFSET},
        )
    except BackendError as error:
        raise StorePathError(str(error)) from error
    text = reply.get("text") if isinstance(reply, dict) else None
    if not isinstance(text, str):
        raise StorePathError(OFFLINE_NOTE)
    return text
