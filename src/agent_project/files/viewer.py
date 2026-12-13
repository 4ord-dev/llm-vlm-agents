"""The file open in place of the chat, and the paths the owner trusts to edit.

Trust is only for the viewer. It does not give the agent any new permission.
"""

from __future__ import annotations

import base64
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from agent_project.consts import IMAGE_SUFFIXES
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import (
    CMD_READ_FILE,
    IMAGE_MAX_BYTES,
    READ_ENCODING_BASE64,
)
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
FILE_IMAGE = "image"
FILE_SVG = "svg"
FILE_BINARY = "binary"
FILE_TOO_LARGE = "too_large"
FILE_ERROR = "error"
MODE_READING = "reading"
MODE_EDITING = "editing"
MODE_VISUAL = "visual"
MODE_SPLIT = "split"
MODE_VIEW = "view"
TRUST_FILES_KEY = "trusted_files"
TRUST_PREFIXES_KEY = "trusted_prefixes"
VIEWER_MODES_KEY = "viewer_modes"
BINARY_MESSAGE = "Preview not available for this file type."
TOO_LARGE_MESSAGE = "This file is too large to preview."
IMAGE_MESSAGE = "Image"
SVG_MESSAGE = "SVG"
SVG_UNREADABLE = "Cannot read this SVG."
NOT_A_FILE = "That path is not a file."
READ_FAILED = "That file could not be read."
DEVICE_EMPTY = "The device sent nothing back."
READ_OFFSET = "0"
SVG_SUFFIX = ".svg"
IMAGE_VIEW_SUFFIXES = IMAGE_SUFFIXES + (".bmp", ".tif", ".tiff")
SVG_PEEK_BYTES = 256
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"
GIF_MAGICS = (b"GIF87a", b"GIF89a")
WEBP_RIFF = b"RIFF"
WEBP_MARK = b"WEBP"
WEBP_MARK_AT = 8
BMP_MAGIC = b"BM"
TIFF_MAGICS = (b"II*\x00", b"MM\x00*")
SVG_OPEN = "<svg"
XML_OPEN = "<?xml"
TOO_LARGE_HINT = "too large"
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
EDITING_MODES = (MODE_EDITING, MODE_SPLIT)
_MARKDOWN_MODES = (MODE_READING, MODE_EDITING, MODE_SPLIT)
_SVG_MODES = (MODE_VISUAL, MODE_EDITING, MODE_SPLIT)
_TEXT_MODES = (MODE_READING, MODE_EDITING)


@dataclass(frozen=True)
class ReadResult:
    """What a read produced. `text` is empty for binary, too large, and errors."""

    text: str
    kind: str
    size: int
    message: str = ""
    data: bytes = b""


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
        modes: ModeMemory | None = None,
        on_mode: Callable[[], None] | None = None,
    ) -> None:
        self._tree = FileTree(store, hub)
        self._hub = hub
        self.trust = trust if trust is not None else TrustStore()
        self.modes = modes if modes is not None else ModeMemory()
        self._on_mode = on_mode
        self.open_file: OpenFile | None = None
        self._body: ReadResult | None = None

    @property
    def text(self) -> str:
        if self._body is None:
            return ""
        return self._body.text

    @property
    def data(self) -> bytes:
        """Image bytes. Empty for text, SVG source, and errors."""
        if self._body is None:
            return b""
        return self._body.data

    def open(self, virtual: str) -> OpenFile:
        """Read one file and show the remembered mode for its kind."""
        location = self._tree.locate(virtual)
        body = self._read(location)
        mode = self.modes.choose(body.kind, self.trust.is_trusted(virtual))
        opened = _opened(location.kind, virtual, location, body, mode)
        self.open_file = opened
        self._body = body
        return opened

    def close(self) -> None:
        """Drop the open file so the chat can come back."""
        self.open_file = None
        self._body = None

    def set_mode(self, mode: str) -> None:
        """Switch to a mode this kind allows. Editing and Split need trust."""
        opened = self.open_file
        if opened is None:
            return
        if mode not in modes_for(opened.kind):
            return
        if mode in EDITING_MODES and not self.trust.is_trusted(opened.virtual):
            return
        self.open_file = replace(opened, mode=mode)
        self.modes.remember(opened.kind, mode)
        if self._on_mode is not None:
            self._on_mode()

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
        suffix = Path(location.companion).suffix.lower()
        wants_bytes = suffix in IMAGE_VIEW_SUFFIXES or suffix == SVG_SUFFIX
        payload: dict[str, str] = {
            "path": location.companion,
            "offset": READ_OFFSET,
        }
        if wants_bytes:
            payload["encoding"] = READ_ENCODING_BASE64
        try:
            reply = self._hub.send(location.device_id, CMD_READ_FILE, payload)
        except BackendError as error:
            if TOO_LARGE_HINT in str(error).casefold():
                return ReadResult("", FILE_TOO_LARGE, 0, TOO_LARGE_MESSAGE)
            return ReadResult("", FILE_ERROR, 0, str(error))
        if not isinstance(reply, dict):
            return ReadResult("", FILE_ERROR, 0, DEVICE_EMPTY)
        if wants_bytes and reply.get("encoding") == READ_ENCODING_BASE64:
            return _from_coded(location.companion, reply.get("data"))
        text = reply.get("text")
        if not isinstance(text, str):
            return ReadResult("", FILE_ERROR, 0, DEVICE_EMPTY)
        return _classify_text(location.companion, text)


def _opened(
    kind: str,
    virtual: str,
    location: Location,
    body: ReadResult,
    mode: str,
) -> OpenFile:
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
        mode,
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
    header = _peek(host, info.st_size)
    if isinstance(header, ReadResult):
        return header
    visual = _is_image(suffix, header) or _is_svg(suffix, header)
    if visual and info.st_size > IMAGE_MAX_BYTES:
        return ReadResult("", FILE_TOO_LARGE, info.st_size, TOO_LARGE_MESSAGE)
    if not visual and suffix in BINARY_SUFFIXES:
        return ReadResult("", FILE_BINARY, info.st_size, BINARY_MESSAGE)
    if not visual and info.st_size > VIEWER_MAX_BYTES:
        return ReadResult("", FILE_TOO_LARGE, info.st_size, TOO_LARGE_MESSAGE)
    raw = _read_raw(host, info.st_size)
    if isinstance(raw, ReadResult):
        return raw
    return _from_raw(host.name, raw)


def _classify_text(path: str, text: str) -> ReadResult:
    raw = text.encode("utf-8")
    size = len(raw)
    suffix = Path(path).suffix.lower()
    if _is_svg(suffix, raw):
        if size > IMAGE_MAX_BYTES:
            return ReadResult("", FILE_TOO_LARGE, size, TOO_LARGE_MESSAGE)
        return ReadResult(text, FILE_SVG, size, "")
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


def modes_for(kind: str) -> tuple[str, ...]:
    """Modes the picker can offer. Images, binary, and errors have none."""
    if kind == FILE_MARKDOWN:
        return _MARKDOWN_MODES
    if kind == FILE_SVG:
        return _SVG_MODES
    if kind == FILE_TEXT:
        return _TEXT_MODES
    return ()


def default_mode(kind: str) -> str:
    """The mode used when nothing was saved, or the saved one needs trust."""
    if kind == FILE_SVG:
        return MODE_VISUAL
    if kind == FILE_IMAGE:
        return MODE_VIEW
    return MODE_READING


class ModeMemory:
    """The last mode used for each file kind. Images are not stored."""

    def __init__(self, saved: dict[str, str] | None = None) -> None:
        self._modes: dict[str, str] = {}
        if saved is None:
            return
        for kind, mode in saved.items():
            self.remember(kind, mode)

    def remember(self, kind: str, mode: str) -> None:
        """Keep `mode` when this kind can use it. Other values are ignored."""
        if mode not in modes_for(kind):
            return
        self._modes[kind] = mode

    def choose(self, kind: str, trusted: bool) -> str:
        """The saved mode, or the default when it is missing or needs trust."""
        fallback = default_mode(kind)
        if not modes_for(kind):
            return fallback
        wanted = self._modes.get(kind, fallback)
        if wanted not in modes_for(kind):
            return fallback
        if wanted in EDITING_MODES and not trusted:
            return fallback
        return wanted

    def save(self, settings: AppSettings, root: Path | None = None) -> None:
        """Write the map into the UI store. Nothing is written to `.env`."""
        save_ui({VIEWER_MODES_KEY: dict(self._modes)}, settings, root)


def load_modes(root: Path | None = None) -> ModeMemory:
    """Modes saved last time. A missing store remembers nothing."""
    raw = load_ui(root).get(VIEWER_MODES_KEY)
    if not isinstance(raw, dict):
        return ModeMemory()
    saved = {
        str(kind): mode
        for kind, mode in raw.items()
        if isinstance(kind, str) and isinstance(mode, str)
    }
    return ModeMemory(saved)


def _peek(host: Path, size: int) -> bytes | ReadResult:
    try:
        with host.open("rb") as handle:
            return handle.read(min(size, SVG_PEEK_BYTES))
    except OSError as error:
        return ReadResult("", FILE_ERROR, size, error.strerror or READ_FAILED)


def _read_raw(host: Path, size: int) -> bytes | ReadResult:
    try:
        return host.read_bytes()
    except OSError as error:
        return ReadResult("", FILE_ERROR, size, error.strerror or READ_FAILED)


def _from_coded(path: str, coded: Any) -> ReadResult:
    if not isinstance(coded, str) or coded == "":
        return ReadResult("", FILE_ERROR, 0, DEVICE_EMPTY)
    try:
        raw = base64.b64decode(coded, validate=True)
    except ValueError:
        return ReadResult("", FILE_ERROR, 0, READ_FAILED)
    return _from_raw(path, raw)


def _from_raw(path: str, raw: bytes) -> ReadResult:
    suffix = Path(path).suffix.lower()
    size = len(raw)
    if _is_image(suffix, raw):
        if size > IMAGE_MAX_BYTES:
            return ReadResult("", FILE_TOO_LARGE, size, TOO_LARGE_MESSAGE)
        return ReadResult("", FILE_IMAGE, size, "", raw)
    if _is_svg(suffix, raw):
        if size > IMAGE_MAX_BYTES:
            return ReadResult("", FILE_TOO_LARGE, size, TOO_LARGE_MESSAGE)
        return _svg_result(raw, size)
    if suffix in BINARY_SUFFIXES or b"\x00" in raw or not _is_utf8(raw):
        return ReadResult("", FILE_BINARY, size, BINARY_MESSAGE)
    if size > VIEWER_MAX_BYTES:
        return ReadResult("", FILE_TOO_LARGE, size, TOO_LARGE_MESSAGE)
    text = raw.decode("utf-8")
    kind = FILE_MARKDOWN if suffix in MARKDOWN_SUFFIXES else FILE_TEXT
    return ReadResult(text, kind, size, "")


def _svg_result(raw: bytes, size: int) -> ReadResult:
    if not _is_utf8(raw):
        return ReadResult("", FILE_SVG, size, SVG_UNREADABLE)
    return ReadResult(raw.decode("utf-8"), FILE_SVG, size, "")


def _is_image(suffix: str, raw: bytes) -> bool:
    if suffix in IMAGE_VIEW_SUFFIXES:
        return True
    return _magic_image(raw)


def _magic_image(raw: bytes) -> bool:
    if raw.startswith((PNG_MAGIC, JPEG_MAGIC, BMP_MAGIC)):
        return True
    if raw.startswith(GIF_MAGICS) or raw.startswith(TIFF_MAGICS):
        return True
    end = WEBP_MARK_AT + len(WEBP_MARK)
    if len(raw) < end or not raw.startswith(WEBP_RIFF):
        return False
    return raw[WEBP_MARK_AT:end] == WEBP_MARK


def _is_svg(suffix: str, raw: bytes) -> bool:
    if suffix == SVG_SUFFIX:
        return True
    if not _is_utf8(raw):
        return False
    return _svg_text(raw.decode("utf-8"))


def _svg_text(text: str) -> bool:
    body = text.lstrip("\ufeff \t\r\n")
    head = body[:SVG_PEEK_BYTES].lower()
    if head.startswith(SVG_OPEN):
        return True
    if not head.startswith(XML_OPEN):
        return False
    parts = head.split("?>", 1)
    if len(parts) < 2:
        return False
    return parts[1].lstrip().startswith(SVG_OPEN)
