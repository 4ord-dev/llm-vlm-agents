"""Create, rename, move, copy, trash, and permanently delete virtual paths.

Trust here is the viewer's trust. It does not grant the agent anything.
Trash moves an item into `/trash`. Delete unlinks it.
"""

from __future__ import annotations

import base64
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from agent_project.consts import (
    DELETE_PERMANENT,
    TRASH_INFO_NAME,
    TRASH_MOUNT_VIRTUAL,
)
from agent_project.devices.backends.base import BackendError
from agent_project.devices.constants import (
    CMD_COPY,
    CMD_DELETE,
    CMD_LIST_DIR,
    CMD_MKDIR,
    CMD_MOVE,
    CMD_READ_FILE,
    CMD_WRITE_FILE,
    READ_ENCODING_BASE64,
)
from agent_project.devices.hub import DeviceHub
from agent_project.devices.namespace import show_path
from agent_project.files.save import emit_path_moved, emit_path_removed
from agent_project.files.trash import (
    empty_trash_host,
    read_original,
    remove_path,
    unique_trash_name,
    write_sidecar,
)
from agent_project.files.tree import (
    KIND_DEVICE,
    KIND_LOCAL,
    FileTree,
    Location,
    emit_folder_changed,
    is_denied_path,
    notify_parents,
)
from agent_project.files.viewer import TrustStore
from agent_project.mounts import Store, StorePathError, normalize_virtual_path

OP_OK = "ok"
OP_EXISTS = "exists"
OP_TRUST = "trust_required"
OP_DENIED = "denied"
OP_READ_ONLY = "read_only"
OP_OFFLINE = "offline"
OP_INVALID = "invalid"
OP_MISSING = "missing"
OP_UNSUPPORTED = "unsupported"
OP_CANCELLED = "cancelled"
OP_ERROR = "error"

CHOICE_REPLACE = "replace"
CHOICE_KEEP = "keep"
CHOICE_CANCEL = "cancel"

INVALID_NAME = "Use a file name without slashes."
DENIED_MESSAGE = "That path is denied."
TRUST_MESSAGE = "Trust this path before changing it."
EXISTS_MESSAGE = "Something with that name is already there."
READ_ONLY_MESSAGE = "That folder is read-only."
OFFLINE_MESSAGE = "The device is offline."
MISSING_MESSAGE = "That path is not there."
NOT_A_FOLDER = "That path is not a folder."
UNSUPPORTED_MESSAGE = "This device cannot do that."
CANCELLED_MESSAGE = "Cancelled."
COPY_WORD = " copy"
COPY_NEXT = 2
ALREADY_TRASHED = "That item is already in Trash."
TRASH_SEALED = "Nothing new can be created in Trash."
TRASH_MISSING = "Trash is not mounted."
NO_ORIGIN = "Where that item came from is not known."
_DOT = "."
_DOTDOT = ".."
_CHOICES = (CHOICE_REPLACE, CHOICE_KEEP, CHOICE_CANCEL)


@dataclass(frozen=True)
class OpResult:
    """One file operation. `paths` lists what still needs trust."""

    status: str
    message: str
    path: str = ""
    paths: tuple[str, ...] = ()
    count: int = 0


class FileOps:
    """Virtual-path file changes for the Files panel."""

    def __init__(
        self,
        store: Store,
        hub: DeviceHub | None = None,
        trust: TrustStore | None = None,
    ) -> None:
        self._store = store
        self._hub = hub
        self._trust = trust if trust is not None else TrustStore()
        self._tree = FileTree(store, hub)

    def create_file(self, folder: str, name: str, choice: str = "") -> OpResult:
        """Create an empty file inside `folder`."""
        return self._create(folder, name, choice, directory=False)

    def create_folder(self, folder: str, name: str, choice: str = "") -> OpResult:
        """Create a folder inside `folder`."""
        return self._create(folder, name, choice, directory=True)

    def rename(self, virtual: str, new_name: str, choice: str = "") -> OpResult:
        """Change the last path component. The parent stays the same."""
        offline = self._guard(virtual)
        if offline is not None:
            return offline
        checked = self._name(new_name)
        if checked is not None:
            return checked
        source = self._existing(virtual)
        if source is not None:
            return source
        parent, _slash, _old = self._clean(virtual).rpartition("/")
        return self._place(virtual, parent or "/", new_name, choice, moving=True)

    def trash(
        self, virtual: str, should_stop: Callable[[], bool] | None = None
    ) -> OpResult:
        """Move the item into `/trash`. A device copy is deleted only after it lands."""
        stop = should_stop or (lambda: False)
        offline = self._guard(virtual)
        if offline is not None:
            return offline
        source = self._existing(virtual)
        if source is not None:
            return source
        cleaned = self._clean(virtual)
        if self._under_trash(cleaned):
            return OpResult(OP_INVALID, ALREADY_TRASHED, cleaned)
        blocked = self._writable(cleaned)
        if blocked is not None:
            return blocked
        trust = self._needs_trust((cleaned,))
        if trust is not None:
            return trust
        if stop():
            return OpResult(OP_CANCELLED, CANCELLED_MESSAGE, cleaned)
        _parent, _slash, name = cleaned.rpartition("/")
        parked = self._park(cleaned, name, stop)
        if isinstance(parked, OpResult):
            return parked
        emit_path_removed(cleaned)
        notify_parents(cleaned, parked)
        return OpResult(OP_OK, "", parked)

    def delete(self, virtual: str) -> OpResult:
        """Permanently remove the item. Bytes are not kept."""
        offline = self._guard(virtual)
        if offline is not None:
            return offline
        source = self._existing(virtual)
        if source is not None:
            return source
        cleaned = self._clean(virtual)
        blocked = self._writable(cleaned)
        if blocked is not None:
            return blocked
        trust = self._needs_trust((cleaned,))
        if trust is not None:
            return trust
        removed = self._destroy(cleaned)
        if removed is not None:
            return removed
        emit_path_removed(cleaned)
        notify_parents(cleaned)
        return OpResult(DELETE_PERMANENT, "", cleaned)

    def restore(self, virtual: str, choice: str = "") -> OpResult:
        """Put a top-level Trash item back under its original name and folder.

        The stored name may differ ("note (2).txt"); the sidecar has the real one.
        """
        cleaned = self._clean(virtual)
        parent, _slash, stored = cleaned.rpartition("/")
        if parent != TRASH_MOUNT_VIRTUAL:
            return OpResult(OP_INVALID, NO_ORIGIN, cleaned)
        host = self._trash_host()
        if isinstance(host, OpResult):
            return host
        original = read_original(host, stored)
        if not original:
            return OpResult(OP_INVALID, NO_ORIGIN, cleaned)
        folder, _slash, name = original.rpartition("/")
        destination = self._folder(folder or "/")
        if isinstance(destination, OpResult):
            return destination
        placed = self._place(cleaned, destination, name, choice, moving=True)
        if placed.status == OP_OK:
            remove_path(host / TRASH_INFO_NAME / f"{stored}.json")
        return placed

    def empty_trash(self) -> OpResult:
        """Permanently remove everything in `/trash`. Returns how many items went."""
        try:
            _virtual, host = self._store.resolve(TRASH_MOUNT_VIRTUAL)
        except StorePathError:
            return OpResult(OP_INVALID, TRASH_MISSING, TRASH_MOUNT_VIRTUAL)
        count = empty_trash_host(host)
        emit_folder_changed(TRASH_MOUNT_VIRTUAL)
        return OpResult(DELETE_PERMANENT, "", TRASH_MOUNT_VIRTUAL, count=count)

    def move(self, src: str, dest_folder: str, choice: str = "") -> OpResult:
        """Move `src` into `dest_folder`, keeping its name."""
        return self._into(src, dest_folder, choice, moving=True)

    def copy(self, src: str, dest_folder: str, choice: str = "") -> OpResult:
        """Copy `src` into `dest_folder`, keeping its name."""
        return self._into(src, dest_folder, choice, moving=False)

    def _create(
        self, folder: str, name: str, choice: str, *, directory: bool
    ) -> OpResult:
        offline = self._guard(folder)
        if offline is not None:
            return offline
        checked = self._name(name)
        if checked is not None:
            return checked
        parent = self._folder(folder)
        if isinstance(parent, OpResult):
            return parent
        if self._under_trash(parent):
            return OpResult(OP_INVALID, TRASH_SEALED, parent)
        target = f"{parent}/{name}"
        denied = self._refuse_denied(target)
        if denied is not None:
            return denied
        blocked = self._writable(parent)
        if blocked is not None:
            return blocked
        trust = self._needs_trust((parent,))
        if trust is not None:
            return trust
        decided = self._decide(target, choice)
        if isinstance(decided, OpResult):
            return decided
        if directory:
            failed = self._make_dir(decided)
        else:
            failed = self._make_file(decided)
        if failed is not None:
            return failed
        notify_parents(decided)
        return OpResult(OP_OK, "", decided)

    def _into(
        self, src: str, dest_folder: str, choice: str, *, moving: bool
    ) -> OpResult:
        offline = self._guard(src, dest_folder)
        if offline is not None:
            return offline
        source = self._existing(src)
        if source is not None:
            return source
        try:
            dest_clean = self._clean(dest_folder)
        except StorePathError as error:
            return OpResult(OP_INVALID, str(error))
        if self._under_trash(dest_clean):
            if moving:
                return self.trash(src)
            return OpResult(OP_INVALID, TRASH_SEALED, dest_clean)
        parent = self._folder(dest_folder)
        if isinstance(parent, OpResult):
            return parent
        _head, _slash, name = self._clean(src).rpartition("/")
        return self._place(src, parent, name, choice, moving=moving)

    def _place(
        self,
        src: str,
        parent: str,
        name: str,
        choice: str,
        *,
        moving: bool,
    ) -> OpResult:
        cleaned = self._clean(src)
        target = f"{parent}/{name}"
        denied = self._refuse_denied(target)
        if denied is not None:
            return denied
        if target == cleaned:
            return OpResult(OP_OK, "", cleaned)
        blocked = self._writable(cleaned if moving else parent)
        if blocked is not None:
            return blocked
        other = self._writable(parent)
        if other is not None:
            return other
        needed = (cleaned, parent) if moving else (parent,)
        trust = self._needs_trust(needed)
        if trust is not None:
            return trust
        decided = self._decide(target, choice)
        if isinstance(decided, OpResult):
            return decided
        replacing = choice == CHOICE_REPLACE
        if moving:
            failed = self._relocate(cleaned, decided, replacing=replacing)
        else:
            failed = self._duplicate(cleaned, decided, replacing=replacing)
        if failed is not None:
            return failed
        if moving:
            self._trust.retarget_files(cleaned, decided)
            emit_path_moved(cleaned, decided)
        notify_parents(cleaned, decided)
        return OpResult(OP_OK, "", decided)

    def _decide(self, target: str, choice: str) -> str | OpResult:
        if choice and choice not in _CHOICES:
            return OpResult(OP_INVALID, INVALID_NAME)
        if not self._exists(target):
            return target
        if not choice:
            return OpResult(OP_EXISTS, EXISTS_MESSAGE, target)
        if choice == CHOICE_CANCEL:
            return OpResult(OP_CANCELLED, CANCELLED_MESSAGE, target)
        if choice == CHOICE_REPLACE:
            return target
        return self._spare(target)

    def _name(self, name: str) -> OpResult | None:
        if (
            not name
            or name in (_DOT, _DOTDOT)
            or "/" in name
            or "\\" in name
            or "\x00" in name
        ):
            return OpResult(OP_INVALID, INVALID_NAME)
        if is_denied_path(f"/{name}"):
            return OpResult(OP_DENIED, DENIED_MESSAGE)
        return None

    def _refuse_denied(self, virtual: str) -> OpResult | None:
        if is_denied_path(virtual):
            return OpResult(OP_DENIED, DENIED_MESSAGE, virtual)
        return None

    def _needs_trust(self, paths: tuple[str, ...]) -> OpResult | None:
        missing = tuple(path for path in paths if not self._trust.is_trusted(path))
        if not missing:
            return None
        return OpResult(OP_TRUST, TRUST_MESSAGE, missing[0], missing)

    def _folder(self, virtual: str) -> str | OpResult:
        try:
            cleaned = self._clean(virtual)
        except StorePathError as error:
            return OpResult(OP_INVALID, str(error))
        denied = self._refuse_denied(cleaned)
        if denied is not None:
            return denied
        if not self._is_dir(cleaned):
            if self._exists(cleaned):
                return OpResult(OP_INVALID, NOT_A_FOLDER, cleaned)
            return OpResult(OP_MISSING, MISSING_MESSAGE, cleaned)
        return cleaned

    def _existing(self, virtual: str) -> OpResult | None:
        try:
            cleaned = self._clean(virtual)
        except StorePathError as error:
            return OpResult(OP_INVALID, str(error))
        denied = self._refuse_denied(cleaned)
        if denied is not None:
            return denied
        if self._root_of(cleaned) == cleaned:
            return OpResult(OP_INVALID, INVALID_NAME, cleaned)
        if not self._exists(cleaned):
            return OpResult(OP_MISSING, MISSING_MESSAGE, cleaned)
        return None

    def _writable(self, virtual: str) -> OpResult | None:
        location = self._locate(virtual)
        if isinstance(location, OpResult):
            return location
        if location.kind == KIND_DEVICE:
            offline = self._offline(location)
            if offline is not None:
                return offline
        if self._read_only(virtual):
            return OpResult(OP_READ_ONLY, READ_ONLY_MESSAGE, virtual)
        return None

    def _guard(self, *paths: str) -> OpResult | None:
        """An offline device is refused before any listing, which would wake it."""
        for path in paths:
            try:
                cleaned = self._clean(path)
            except StorePathError:
                continue
            if not cleaned.startswith("/device/"):
                continue
            located = self._locate(cleaned)
            if isinstance(located, OpResult) or located.kind != KIND_DEVICE:
                continue
            offline = self._offline(located)
            if offline is not None:
                return offline
        return None

    def _offline(self, location: Location) -> OpResult | None:
        if self._hub is None:
            return OpResult(OP_OFFLINE, OFFLINE_MESSAGE)
        try:
            device = self._hub.device(location.device_id)
        except BackendError as error:
            return OpResult(OP_ERROR, str(error))
        if not device.online:
            return OpResult(OP_OFFLINE, OFFLINE_MESSAGE, location.device_id)
        return None

    def _read_only(self, virtual: str) -> bool:
        cleaned = self._clean(virtual)
        for root in self._tree.list_roots():
            if not root.read_only:
                continue
            if cleaned == root.virtual or cleaned.startswith(f"{root.virtual}/"):
                return True
        return False

    def _exists(self, virtual: str) -> bool:
        location = self._locate(virtual)
        if isinstance(location, OpResult):
            return False
        if location.kind == KIND_LOCAL:
            return Path(location.host).exists()
        return self._remote_exists(location)

    def _is_dir(self, virtual: str) -> bool:
        location = self._locate(virtual)
        if isinstance(location, OpResult):
            return False
        if location.kind == KIND_LOCAL:
            return Path(location.host).is_dir()
        return self._remote_kind(location, want_dir=True)

    def _remote_exists(self, location: Location) -> bool:
        virtual = show_path(location.device_id, location.companion)
        for root in self._tree.list_roots():
            if root.virtual == virtual:
                return True
        _parent, _slash, name = location.companion.rpartition("/")
        return self._listed(location, name) is not None

    def _listed(self, location: Location, name: str) -> bool | None:
        """Whether `name` is in the parent listing. None when the list fails."""
        parent, _slash, _name = location.companion.rpartition("/")
        if self._hub is None:
            return None
        try:
            reply = self._hub.send(
                location.device_id, CMD_LIST_DIR, {"path": parent or "/"}
            )
        except BackendError:
            return None
        entries = reply.get("entries") if isinstance(reply, dict) else None
        if not isinstance(entries, list):
            return None
        for item in entries:
            item_name, is_dir = _entry_name(item)
            if item_name == name:
                return is_dir
        return None

    def _remote_kind(self, location: Location, *, want_dir: bool) -> bool:
        virtual = show_path(location.device_id, location.companion)
        for root in self._tree.list_roots():
            if root.virtual == virtual:
                return True
        _parent, _slash, name = location.companion.rpartition("/")
        listed = self._listed(location, name)
        if listed is None:
            return False
        if want_dir:
            return listed
        return True

    def _make_file(self, virtual: str) -> OpResult | None:
        location = self._locate_new(virtual)
        if isinstance(location, OpResult):
            return location
        if location.kind == KIND_LOCAL:
            try:
                host = Path(location.host)
                host.parent.mkdir(parents=True, exist_ok=True)
                if host.is_dir():
                    shutil.rmtree(host)
                host.write_bytes(b"")
            except OSError as error:
                return OpResult(OP_ERROR, error.strerror or str(error), virtual)
            return None
        return self._send(
            location,
            CMD_WRITE_FILE,
            {"path": location.companion, "text": "", "overwrite": True},
        )

    def _make_dir(self, virtual: str) -> OpResult | None:
        location = self._locate_new(virtual)
        if isinstance(location, OpResult):
            return location
        if location.kind == KIND_LOCAL:
            try:
                host = Path(location.host)
                if host.is_file():
                    host.unlink()
                elif host.is_dir():
                    shutil.rmtree(host)
                host.mkdir(parents=True)
            except OSError as error:
                return OpResult(OP_ERROR, error.strerror or str(error), virtual)
            return None
        failed = self._send(location, CMD_MKDIR, {"path": location.companion})
        if failed is None or failed.status != OP_ERROR:
            return failed
        if "already exist" in failed.message.casefold():
            return None
        return failed

    def _relocate(self, src: str, dest: str, *, replacing: bool) -> OpResult | None:
        source = self._locate(src)
        target = self._locate_new(dest)
        if isinstance(source, OpResult):
            return source
        if isinstance(target, OpResult):
            return target
        if source.kind == KIND_LOCAL and target.kind == KIND_LOCAL:
            return self._local_move(Path(source.host), Path(target.host), replacing)
        if source.kind != KIND_DEVICE or target.kind != KIND_DEVICE:
            return OpResult(OP_UNSUPPORTED, UNSUPPORTED_MESSAGE)
        if source.device_id != target.device_id:
            return OpResult(OP_UNSUPPORTED, UNSUPPORTED_MESSAGE)
        if replacing and self._exists(dest):
            removed = self._remote_remove(target)
            if removed is not None:
                return removed
        return self._send(
            source,
            CMD_MOVE,
            {"path": source.companion, "to": target.companion},
        )

    def _duplicate(self, src: str, dest: str, *, replacing: bool) -> OpResult | None:
        source = self._locate(src)
        target = self._locate_new(dest)
        if isinstance(source, OpResult):
            return source
        if isinstance(target, OpResult):
            return target
        if source.kind == KIND_LOCAL and target.kind == KIND_LOCAL:
            return self._local_copy(Path(source.host), Path(target.host), replacing)
        if source.kind != KIND_DEVICE or target.kind != KIND_DEVICE:
            return OpResult(OP_UNSUPPORTED, UNSUPPORTED_MESSAGE)
        if source.device_id != target.device_id:
            return OpResult(OP_UNSUPPORTED, UNSUPPORTED_MESSAGE)
        missing = self._supports(source, CMD_COPY)
        if missing is not None:
            return missing
        if replacing and self._exists(dest):
            removed = self._remote_remove(target)
            if removed is not None:
                return removed
        return self._send(
            source,
            CMD_COPY,
            {"path": source.companion, "to": target.companion},
        )

    def _local_move(
        self, source: Path, target: Path, replacing: bool
    ) -> OpResult | None:
        try:
            if replacing and target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(source), str(target))
        except OSError as error:
            return OpResult(OP_ERROR, error.strerror or str(error))
        return None

    def _local_copy(
        self, source: Path, target: Path, replacing: bool
    ) -> OpResult | None:
        try:
            if replacing and target.exists():
                if target.is_dir():
                    shutil.rmtree(target)
                else:
                    target.unlink()
            target.parent.mkdir(parents=True, exist_ok=True)
            if source.is_dir():
                shutil.copytree(source, target)
                return None
            shutil.copy2(source, target)
        except OSError as error:
            return OpResult(OP_ERROR, error.strerror or str(error))
        return None

    def _under_trash(self, virtual: str) -> bool:
        cleaned = self._clean(virtual)
        return cleaned == TRASH_MOUNT_VIRTUAL or cleaned.startswith(
            f"{TRASH_MOUNT_VIRTUAL}/"
        )

    def _trash_host(self) -> Path | OpResult:
        try:
            _virtual, host = self._store.resolve(TRASH_MOUNT_VIRTUAL)
        except StorePathError:
            return OpResult(OP_INVALID, TRASH_MISSING, TRASH_MOUNT_VIRTUAL)
        host.mkdir(parents=True, exist_ok=True)
        return host

    def _park(
        self, cleaned: str, name: str, stop: Callable[[], bool]
    ) -> str | OpResult:
        host = self._trash_host()
        if isinstance(host, OpResult):
            return host
        taken = {item.name for item in host.iterdir() if item.name != TRASH_INFO_NAME}
        stored = unique_trash_name(name, taken)
        destination = f"{TRASH_MOUNT_VIRTUAL}/{stored}"
        target = host / stored
        located = self._locate(cleaned)
        if isinstance(located, OpResult):
            return located
        if located.kind == KIND_LOCAL:
            failed = self._local_move(Path(located.host), target, False)
            if failed is not None:
                return failed
            write_sidecar(host, stored, cleaned)
            return destination
        failed = self._copy_device(located, target)
        if failed is not None:
            remove_path(target)
            return failed
        if stop():
            remove_path(target)
            return OpResult(OP_CANCELLED, CANCELLED_MESSAGE, cleaned)
        removed = self._remote_remove(located)
        if removed is not None:
            remove_path(target)
            return removed
        write_sidecar(host, stored, cleaned)
        return destination

    def _copy_device(self, location: Location, dest: Path) -> OpResult | None:
        if self._remote_kind(location, want_dir=True):
            try:
                dest.mkdir(parents=True, exist_ok=True)
            except OSError as error:
                return OpResult(OP_ERROR, error.strerror or str(error))
            children = self._device_children(location)
            if isinstance(children, OpResult):
                return children
            for child_name, _is_dir in children:
                companion = f"{location.companion.rstrip('/')}/{child_name}"
                child = Location(KIND_DEVICE, "", location.device_id, companion)
                failed = self._copy_device(child, dest / child_name)
                if failed is not None:
                    return failed
            return None
        payload = self._read_device_bytes(location)
        if isinstance(payload, OpResult):
            return payload
        try:
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(payload)
        except OSError as error:
            return OpResult(OP_ERROR, error.strerror or str(error))
        return None

    def _device_children(self, location: Location) -> list[tuple[str, bool]] | OpResult:
        if self._hub is None:
            return OpResult(OP_OFFLINE, OFFLINE_MESSAGE)
        try:
            reply = self._hub.send(
                location.device_id,
                CMD_LIST_DIR,
                {"path": location.companion or "/"},
            )
        except BackendError as error:
            return OpResult(OP_ERROR, str(error), location.companion)
        entries = reply.get("entries") if isinstance(reply, dict) else None
        if not isinstance(entries, list):
            return OpResult(OP_ERROR, MISSING_MESSAGE, location.companion)
        children: list[tuple[str, bool]] = []
        for item in entries:
            item_name, is_dir = _entry_name(item)
            if not item_name or is_denied_path(f"/{item_name}"):
                continue
            children.append((item_name, is_dir))
        return children

    def _read_device_bytes(self, location: Location) -> bytes | OpResult:
        if self._hub is None:
            return OpResult(OP_OFFLINE, OFFLINE_MESSAGE)
        try:
            reply = self._hub.send(
                location.device_id,
                CMD_READ_FILE,
                {"path": location.companion},
            )
        except BackendError as error:
            if "not text" not in str(error).casefold():
                return OpResult(OP_ERROR, str(error), location.companion)
            try:
                reply = self._hub.send(
                    location.device_id,
                    CMD_READ_FILE,
                    {
                        "path": location.companion,
                        "encoding": READ_ENCODING_BASE64,
                    },
                )
            except BackendError as again:
                return OpResult(OP_ERROR, str(again), location.companion)
        if not isinstance(reply, dict):
            return OpResult(OP_ERROR, MISSING_MESSAGE, location.companion)
        if reply.get("encoding") == READ_ENCODING_BASE64:
            try:
                return base64.b64decode(str(reply.get("data") or ""))
            except ValueError:
                return OpResult(OP_ERROR, MISSING_MESSAGE, location.companion)
        if "text" in reply:
            return str(reply["text"]).encode("utf-8")
        return OpResult(OP_ERROR, MISSING_MESSAGE, location.companion)

    def _destroy(self, virtual: str) -> OpResult | None:
        location = self._locate(virtual)
        if isinstance(location, OpResult):
            return location
        if location.kind == KIND_LOCAL:
            try:
                remove_path(Path(location.host))
            except OSError as error:
                return OpResult(OP_ERROR, error.strerror or str(error), virtual)
            return None
        return self._remote_remove(location)

    def _spare(self, target: str) -> str:
        parent, _slash, name = target.rpartition("/")
        base, suffix = _split_name(name)
        taken = self._child_names(parent)
        candidate = f"{base}{COPY_WORD}{suffix}"
        number = COPY_NEXT
        while candidate in taken:
            candidate = f"{base}{COPY_WORD} {number}{suffix}"
            number += 1
        return f"{parent}/{candidate}"

    def _child_names(self, folder: str) -> set[str]:
        try:
            return {entry.name for entry in self._tree.list_children(folder)}
        except StorePathError:
            return set()

    def _root_of(self, virtual: str) -> str:
        cleaned = self._clean(virtual)
        best = ""
        for root in self._tree.list_roots():
            if cleaned == root.virtual or cleaned.startswith(f"{root.virtual}/"):
                if len(root.virtual) > len(best):
                    best = root.virtual
        if best:
            return best
        parent, _slash, _name = cleaned.rpartition("/")
        return parent or cleaned

    def _locate(self, virtual: str) -> Location | OpResult:
        try:
            return self._tree.locate(self._clean(virtual))
        except StorePathError as error:
            return OpResult(OP_MISSING, str(error) or MISSING_MESSAGE, virtual)

    def _locate_new(self, virtual: str) -> Location | OpResult:
        """A path that may not exist yet. Device paths still resolve."""
        cleaned = self._clean(virtual)
        if cleaned.startswith("/device/"):
            try:
                return self._tree.locate(cleaned)
            except StorePathError as error:
                text = str(error)
                if "not a file" in text.casefold() or "not there" in text.casefold():
                    return self._device_location(cleaned)
                return OpResult(OP_ERROR, text, cleaned)
        try:
            _virtual, host = self._store.resolve(cleaned)
        except StorePathError as error:
            return OpResult(OP_INVALID, str(error), cleaned)
        return Location(KIND_LOCAL, str(host), "", "")

    def _device_location(self, virtual: str) -> Location | OpResult:
        parts = [part for part in virtual.split("/") if part]
        if len(parts) < 3 or parts[0] != "device":
            return OpResult(OP_INVALID, INVALID_NAME, virtual)
        device_id = parts[1]
        companion = "/" + "/".join(parts[2:])
        parent = companion.rpartition("/")[0] or "/"
        try:
            parent_virtual = show_path(device_id, parent)
            located = self._tree.locate(parent_virtual)
        except StorePathError as error:
            return OpResult(OP_MISSING, str(error), virtual)
        if located.kind != KIND_DEVICE:
            return OpResult(OP_MISSING, MISSING_MESSAGE, virtual)
        return Location(KIND_DEVICE, "", device_id, companion)

    def _supports(self, location: Location, command: str) -> OpResult | None:
        if self._hub is None:
            return OpResult(OP_OFFLINE, OFFLINE_MESSAGE)
        try:
            device = self._hub.device(location.device_id)
        except BackendError as error:
            return OpResult(OP_ERROR, str(error))
        if command in device.capabilities:
            return None
        return OpResult(OP_UNSUPPORTED, UNSUPPORTED_MESSAGE, location.device_id)

    def _send(
        self, location: Location, command: str, args: dict[str, str | bool]
    ) -> OpResult | None:
        missing = self._supports(location, command)
        if missing is not None:
            return missing
        if self._hub is None:
            return OpResult(OP_OFFLINE, OFFLINE_MESSAGE)
        try:
            self._hub.send(location.device_id, command, args)
        except BackendError as error:
            return OpResult(OP_ERROR, str(error), location.companion)
        return None

    def _remote_remove(self, location: Location) -> OpResult | None:
        return self._send(location, CMD_DELETE, {"path": location.companion})

    def _clean(self, virtual: str) -> str:
        return normalize_virtual_path(virtual)


def _entry_name(item: object) -> tuple[str, bool]:
    if isinstance(item, str):
        return item.rstrip("/"), item.endswith("/")
    if not isinstance(item, dict):
        return "", False
    raw = str(item.get("name") or "")
    kind = str(item.get("kind", ""))
    is_dir = bool(item.get("is_dir")) or kind == "dir" or raw.endswith("/")
    return raw.rstrip("/"), is_dir


def _split_name(name: str) -> tuple[str, str]:
    if "." not in name or name.startswith("."):
        return name, ""
    base, suffix = name.rsplit(".", 1)
    return base, f".{suffix}"
