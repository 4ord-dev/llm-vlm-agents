"""The file open in place of the chat, and the paths the owner trusts to edit.

Trust is only for the viewer. It does not give the agent any new permission.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from agent_project.consts import IMAGE_SUFFIXES
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import CMD_READ_FILE
from agent_project.devices.hub import DeviceHub
from agent_project.files.tree import (
    KIND_DEVICE,
    OFFLINE_NOTE,
    PATH_DENIED,
    FileTree,
    Location,
    is_denied_path,
    moved_path,
)
from agent_project.mounts import Store, StorePathError, normalize_virtual_path
from agent_project.settings import AppSettings
from agent_project.settings_store import load_ui, save_ui

FILE_MARKDOWN = "markdown"
FILE_TEXT = "text"
FILE_BINARY = "binary"
FILE_TOO_LARGE = "too_large"
FILE_ERROR = "error"
MODE_READING = "reading"
MODE_EDITING = "editing"
TRUST_FILES_KEY = "trusted_files"
TRUST_PREFIXES_KEY = "trusted_prefixes"
BINARY_MESSAGE = "Preview not available for this file type."
TOO_LARGE_MESSAGE = "This file is too large to preview."
NOT_A_FILE = "That path is not a file."
READ_FAILED = "That file could not be read."
DEVICE_EMPTY = "The device sent nothing back."
READ_OFFSET = "0"
_MIB = 2
_BYTES_PER_KIB = 1024
VIEWER_MAX_BYTES = _MIB * _BYTES_PER_KIB * _BYTES_PER_KIB
MARKDOWN_SUFFIXES = (".md", ".markdown")
BINARY_SUFFIXES = IMAGE_SUFFIXES + (
    ".pdf",
    ".zip",
    ".gz",
    ".bin",
    ".exe",
    ".mp3",
    ".mp4",
    ".wav",
    ".sqlite",
    ".pyc",
    ".woff",
    ".ico",
)
_MODES = (MODE_READING, MODE_EDITING)


@dataclass(frozen=True)
class ReadResult:
    """What a read produced. `text` is empty for binary, too large, and errors."""

    text: str
    kind: str
    size: int
    message: str = ""


@dataclass(frozen=True)
class OpenFile:
    """The file standing in for the chat. `real` is the host path, or device:path."""

    virtual: str
    real: str
    name: str
    kind: str
    mode: str
    modified: bool = False
    device_id: str = ""
    message: str = ""
    size: int = 0


class TrustStore:
    """Virtual files and folder prefixes the owner allows the viewer to edit."""

    def __init__(
        self,
        files: tuple[str, ...] = (),
        prefixes: tuple[str, ...] = (),
    ) -> None:
        self._files = set(files)
        self._prefixes = set(prefixes)

    def is_trusted(self, virtual: str) -> bool:
        """True for this file, or when a trusted prefix is a parent path."""
        cleaned = normalize_virtual_path(virtual)
        if cleaned in self._files:
            return True
        parts = _parts(cleaned)
        for prefix in self._prefixes:
            head = _parts(prefix)
            if parts[: len(head)] == head:
                return True
        return False

    def trust_file(self, virtual: str) -> None:
        """Remember this one virtual file. A denied path is rejected."""
        self._files.add(self._clean(virtual))

    def trust_path(self, prefix: str) -> None:
        """Trust a folder and everything under it, by path components."""
        self._prefixes.add(self._clean(prefix))

    def retarget_files(self, old: str, new: str) -> bool:
        """Move exact file trusts under `old` to `new`. Prefix trusts stay put."""
        updated: set[str] = set()
        changed = False
        for path in self._files:
            shifted = moved_path(path, old, new)
            if shifted is None or shifted == path:
                updated.add(path)
                continue
            updated.add(shifted)
            changed = True
        if changed:
            self._files = updated
        return changed

    def save(self, settings: AppSettings, root: Path | None = None) -> None:
        """Write the lists into the UI store. Nothing is written to `.env`."""
        save_ui(
            {
                TRUST_FILES_KEY: sorted(self._files),
                TRUST_PREFIXES_KEY: sorted(self._prefixes),
            },
            settings,
            root,
        )

    def _clean(self, virtual: str) -> str:
        cleaned = normalize_virtual_path(virtual)
        if is_denied_path(cleaned):
            raise StorePathError(PATH_DENIED)
        return cleaned


def load_trust(root: Path | None = None) -> TrustStore:
    """The trust lists saved last time. A missing store is empty."""
    ui = load_ui(root)
    files = _strings(ui.get(TRUST_FILES_KEY))
    prefixes = _strings(ui.get(TRUST_PREFIXES_KEY))
    return TrustStore(files, prefixes)


class ViewerState:
    """Which file is open, its text, and the mode. Close returns to the chat."""

    def __init__(
        self,
        store: Store,
        hub: DeviceHub | None = None,
        trust: TrustStore | None = None,
    ) -> None:
        self._tree = FileTree(store, hub)
        self._hub = hub
        self.trust = trust if trust is not None else TrustStore()
        self.open_file: OpenFile | None = None
        self._body: ReadResult | None = None

    @property
    def text(self) -> str:
        if self._body is None:
            return ""
        return self._body.text

    def open(self, virtual: str) -> OpenFile:
        """Read one file and show it in Reading mode. Denied paths are not read."""
        location = self._tree.locate(virtual)
        body = self._read(location)
        opened = _opened(location.kind, virtual, location, body)
        self.open_file = opened
        self._body = body
        return opened

    def close(self) -> None:
        """Drop the open file so the chat can come back."""
        self.open_file = None
        self._body = None

    def set_mode(self, mode: str) -> None:
        """Switch Reading and Editing. Editing an untrusted file stays Reading."""
        if self.open_file is None:
            return
        if mode not in _MODES:
            return
        if mode == MODE_EDITING and not self.trust.is_trusted(self.open_file.virtual):
            return
        self.open_file = replace(self.open_file, mode=mode)

    def _read(self, location: Location) -> ReadResult:
        if location.kind == KIND_DEVICE:
            return self._read_device(location)
        return _read_local(Path(location.host))

    def _read_device(self, location: Location) -> ReadResult:
        if self._hub is None:
            return ReadResult("", FILE_ERROR, 0, OFFLINE_NOTE)
        try:
            device = self._hub.device(location.device_id)
        except BackendError as error:
            return ReadResult("", FILE_ERROR, 0, str(error))
        if not device.online:
            return ReadResult("", FILE_ERROR, 0, OFFLINE_NOTE)
        try:
            reply = self._hub.send(
                location.device_id,
                CMD_READ_FILE,
                {"path": location.companion, "offset": READ_OFFSET},
            )
        except BackendError as error:
            return ReadResult("", FILE_ERROR, 0, str(error))
        text = reply.get("text") if isinstance(reply, dict) else None
        if not isinstance(text, str):
            return ReadResult("", FILE_ERROR, 0, DEVICE_EMPTY)
        return _classify_text(location.companion, text)


def _opened(kind: str, virtual: str, location: Location, body: ReadResult) -> OpenFile:
    name = _parts(virtual)[-1] if _parts(virtual) else virtual
    if kind == KIND_DEVICE:
        real = f"{location.device_id}:{location.companion}"
        device_id = location.device_id
    else:
        real = location.host
        device_id = ""
    return OpenFile(
        virtual,
        real,
        name,
        body.kind,
        MODE_READING,
        False,
        device_id,
        body.message,
        body.size,
    )


def _read_local(host: Path) -> ReadResult:
    try:
        info = host.stat()
    except OSError as error:
        return ReadResult("", FILE_ERROR, 0, error.strerror or READ_FAILED)
    if not host.is_file():
        return ReadResult("", FILE_ERROR, info.st_size, NOT_A_FILE)
    suffix = host.suffix.lower()
    if suffix in BINARY_SUFFIXES:
        return ReadResult("", FILE_BINARY, info.st_size, BINARY_MESSAGE)
    if info.st_size > VIEWER_MAX_BYTES:
        return ReadResult("", FILE_TOO_LARGE, info.st_size, TOO_LARGE_MESSAGE)
    try:
        raw = host.read_bytes()
    except OSError as error:
        return ReadResult("", FILE_ERROR, info.st_size, error.strerror or READ_FAILED)
    if b"\x00" in raw or not _is_utf8(raw):
        return ReadResult("", FILE_BINARY, info.st_size, BINARY_MESSAGE)
    text = raw.decode("utf-8")
    kind = FILE_MARKDOWN if suffix in MARKDOWN_SUFFIXES else FILE_TEXT
    return ReadResult(text, kind, info.st_size, "")


def _classify_text(path: str, text: str) -> ReadResult:
    raw = text.encode("utf-8")
    size = len(raw)
    suffix = Path(path).suffix.lower()
    if suffix in BINARY_SUFFIXES or "\x00" in text:
        return ReadResult("", FILE_BINARY, size, BINARY_MESSAGE)
    if size > VIEWER_MAX_BYTES:
        return ReadResult("", FILE_TOO_LARGE, size, TOO_LARGE_MESSAGE)
    kind = FILE_MARKDOWN if suffix in MARKDOWN_SUFFIXES else FILE_TEXT
    return ReadResult(text, kind, size, "")


def _is_utf8(raw: bytes) -> bool:
    try:
        raw.decode("utf-8")
    except UnicodeDecodeError:
        return False
    return True


def _parts(virtual: str) -> list[str]:
    return [part for part in virtual.split("/") if part]


def _strings(value: Any) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))
