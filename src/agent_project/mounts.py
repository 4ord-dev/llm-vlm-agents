"""Virtual store mounts. Tools never see raw host paths."""

from dataclasses import dataclass
from pathlib import Path

from agent_project.consts import (
    APP_DIR_NAME,
    DEFAULT_MOUNT_HOST_NAME,
    DEFAULT_MOUNT_VIRTUAL,
    DEVICE_NAMESPACE_ROOTS,
    NOTES_DIR_NAME,
    NOTES_MOUNT_VIRTUAL,
    RESERVED_VIRTUAL_ROOTS,
    TRASH_DIR_NAME,
    TRASH_MOUNT_VIRTUAL,
)


class StorePathError(ValueError):
    """A path is missing, not virtual, or outside a mount."""


@dataclass(frozen=True)
class Mount:
    """One host folder shown to the model as a virtual root."""

    virtual_root: str
    host_root: Path


def is_reserved_mount(virtual: str) -> bool:
    """True when the first component is home, device, port, or bluetooth."""
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError:
        return False
    root = "/" + cleaned.strip("/").split("/", 1)[0]
    reserved = {item.casefold() for item in DEVICE_NAMESPACE_ROOTS}
    return root.casefold() in reserved


def reserved_mount_message(virtual: str) -> str:
    """Why a mount name cannot be used."""
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError:
        return "That path is reserved for devices."
    root = "/" + cleaned.strip("/").split("/", 1)[0]
    folded = root.casefold()
    shown = next(
        item for item in DEVICE_NAMESPACE_ROOTS if item.casefold() == folded
    )
    return f"{shown} is reserved for devices."


def normalize_virtual_path(path: str) -> str:
    """Accept only Linux-style virtual paths. Reject host paths and parent segments."""
    if path is None or not str(path).strip():
        raise StorePathError("Use a virtual path such as /data/notes.txt.")

    cleaned = str(path).strip().replace("\\", "/")
    if cleaned.startswith("//") or ":" in cleaned:
        raise StorePathError("Use a virtual path such as /data/notes.txt.")
    if not cleaned.startswith("/"):
        raise StorePathError("Use a virtual path such as /data/notes.txt.")

    parts: list[str] = []
    for part in cleaned.split("/"):
        if part in ("", "."):
            continue
        if part == "..":
            raise StorePathError("Parent segments are not allowed.")
        parts.append(part)
    return "/" + "/".join(parts)


class Store:
    """Resolve virtual paths onto owner-selected host folders."""

    def __init__(
        self,
        mounts: list[Mount],
        hidden_roots: list[Path] | tuple[Path, ...] | None = None,
    ) -> None:
        if not mounts:
            raise StorePathError("At least one mount is required.")
        self._mounts = tuple(
            Mount(normalize_virtual_path(item.virtual_root), item.host_root.resolve())
            for item in mounts
        )
        self._hidden_roots = tuple(
            Path(item).expanduser().resolve() for item in hidden_roots or ()
        )

    @property
    def hidden_roots(self) -> tuple[Path, ...]:
        return self._hidden_roots

    @property
    def virtual_roots(self) -> tuple[str, ...]:
        return tuple(item.virtual_root for item in self._mounts)

    def resolve(self, virtual_path: str) -> tuple[str, Path]:
        """Return the normalized virtual path and the host path inside a mount."""
        virtual = normalize_virtual_path(virtual_path)
        mount = self._mount_for(virtual)
        relative = virtual[len(mount.virtual_root) :].lstrip("/")
        host = mount.host_root / relative if relative else mount.host_root
        host = host.resolve()
        if not host.is_relative_to(mount.host_root):
            raise StorePathError("That path is outside the mount.")
        if self.is_hidden(host, mount):
            raise StorePathError("That path is reserved for Agentic.")
        return virtual, host

    def to_virtual(self, host_path: Path) -> str:
        """Map a host path back to the virtual path the model may see."""
        host = host_path.resolve()
        for mount in self._mounts:
            if not host.is_relative_to(mount.host_root):
                continue
            relative = host.relative_to(mount.host_root).as_posix()
            if relative == ".":
                return mount.virtual_root
            return f"{mount.virtual_root}/{relative}"
        raise StorePathError("That host path is not on a mounted store.")

    def iter_mounts(self) -> tuple[Mount, ...]:
        return self._mounts

    def mount_for(self, virtual_path: str) -> Mount:
        return self._mount_for(normalize_virtual_path(virtual_path))

    def is_hidden(self, host: Path, mount: Mount | None = None) -> bool:
        """True when a workspace or home .agentic tree is reached via another mount."""
        target = host.resolve()
        if mount is not None and mount.virtual_root in RESERVED_VIRTUAL_ROOTS:
            return False
        if target.name == APP_DIR_NAME and mount is not None:
            if mount.virtual_root not in RESERVED_VIRTUAL_ROOTS:
                if target == (mount.host_root / APP_DIR_NAME).resolve() or (
                    target.is_relative_to(mount.host_root)
                    and APP_DIR_NAME in target.relative_to(mount.host_root).parts
                ):
                    return True
        for hidden in self._hidden_roots:
            if target == hidden or target.is_relative_to(hidden):
                if mount is not None and mount.virtual_root in RESERVED_VIRTUAL_ROOTS:
                    return False
                return True
        return False

    def _mount_for(self, virtual: str) -> Mount:
        matches = [
            mount
            for mount in self._mounts
            if virtual == mount.virtual_root
            or virtual.startswith(f"{mount.virtual_root}/")
        ]
        if not matches:
            raise StorePathError("That path is not on a mounted store.")
        return max(matches, key=lambda mount: len(mount.virtual_root))


def default_store(project_root: Path | None = None) -> Store:
    """Map data, notes, and trash onto /data, /notes, and /trash."""
    root = project_root or Path.cwd()
    notes_host = root / NOTES_DIR_NAME
    notes_host.mkdir(parents=True, exist_ok=True)
    trash = root / TRASH_DIR_NAME
    trash.mkdir(parents=True, exist_ok=True)
    store = Store(
        [
            Mount(DEFAULT_MOUNT_VIRTUAL, root / DEFAULT_MOUNT_HOST_NAME),
            Mount(NOTES_MOUNT_VIRTUAL, notes_host),
            Mount(TRASH_MOUNT_VIRTUAL, trash),
        ]
    )
    from agent_project.files.trash import migrate_legacy_trash

    migrate_legacy_trash(store)
    return store
