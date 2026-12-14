"""The /trash root: legacy migration, collision names, and sidecars.

Each management root has one trash folder, the same way it has data and notes.
Nothing here follows a symlink out of that folder.
"""

from __future__ import annotations

import json
import logging
import shutil
from datetime import UTC, datetime
from pathlib import Path

from agent_project.consts import (
    LEGACY_TRASH_NAME,
    TRASH_COLLISION_START,
    TRASH_INFO_NAME,
    TRASH_MOUNT_VIRTUAL,
    TRASH_TIME_FORMAT,
)
from agent_project.mounts import Store, StorePathError

_LOG = logging.getLogger(__name__)
_MIGRATED = False
_DOT = "."


def migration_finished() -> bool:
    """True after a migration pass has run in this process."""
    return _MIGRATED


def set_migration_finished(done: bool) -> None:
    """Tests reset the hide flag. Production calls migrate_legacy_trash."""
    global _MIGRATED
    _MIGRATED = done


def unique_trash_name(name: str, taken: set[str]) -> str:
    """`name`, then `name (2)`, keeping the extension."""
    if name not in taken:
        return name
    base, suffix = _split_name(name)
    number = TRASH_COLLISION_START
    while True:
        candidate = f"{base} ({number}){suffix}"
        if candidate not in taken:
            return candidate
        number += 1


def write_sidecar(trash_host: Path, stored: str, original: str) -> None:
    """Remember where a trashed item came from. The `.info` folder stays hidden."""
    folder = trash_host / TRASH_INFO_NAME
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime(TRASH_TIME_FORMAT)
    payload = {"original": original, "trashed_at": stamp}
    target = folder / f"{stored}.json"
    target.write_text(json.dumps(payload) + "\n", encoding="utf-8")


def read_original(trash_host: Path, stored: str) -> str:
    """Where a trashed item came from, or an empty string when nothing is known."""
    target = trash_host / TRASH_INFO_NAME / f"{stored}.json"
    try:
        payload = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return ""
    original = payload.get("original") if isinstance(payload, dict) else None
    return original if isinstance(original, str) else ""


def remove_path(path: Path) -> None:
    """Delete a file or folder. A symlink is unlinked, never followed."""
    if path.is_symlink():
        path.unlink()
        return
    if not path.exists():
        return
    if path.is_dir():
        for child in list(path.iterdir()):
            remove_path(child)
        path.rmdir()
        return
    path.unlink()


def empty_trash_host(host: Path) -> int:
    """Permanently remove everything in this trash folder. Returns the count."""
    if host.is_symlink() or not host.is_dir():
        return 0
    count = 0
    for child in list(host.iterdir()):
        if child.name == TRASH_INFO_NAME:
            continue
        count += 1
        remove_path(child)
    info = host / TRASH_INFO_NAME
    if info.is_symlink() or info.exists():
        remove_path(info)
    return count


def migrate_legacy_trash(store: Store) -> int:
    """Move leftover `.trash` folders into `/trash`. Idempotent. Returns the count."""
    global _MIGRATED
    moved = 0
    try:
        _virtual, trash_host = store.resolve(TRASH_MOUNT_VIRTUAL)
    except StorePathError:
        _MIGRATED = True
        return 0
    trash_host.mkdir(parents=True, exist_ok=True)
    for mount in store.iter_mounts():
        if mount.virtual_root == TRASH_MOUNT_VIRTUAL:
            continue
        legacy = mount.host_root / LEGACY_TRASH_NAME
        if legacy.is_symlink() or not legacy.is_dir():
            continue
        moved += _drain(mount.virtual_root, legacy, trash_host)
    _MIGRATED = True
    return moved


def _drain(root: str, legacy: Path, trash_host: Path) -> int:
    moved = 0
    for child in list(legacy.iterdir()):
        stored = unique_trash_name(child.name, _taken(trash_host))
        dest = trash_host / stored
        try:
            shutil.move(str(child), str(dest))
        except OSError:
            _LOG.exception("Could not migrate %s", child)
            continue
        original = f"{root}/{LEGACY_TRASH_NAME}/{child.name}"
        write_sidecar(trash_host, stored, original)
        _LOG.info("Migrated %s into /trash as %s", original, stored)
        moved += 1
    if legacy.is_dir() and not any(legacy.iterdir()):
        legacy.rmdir()
    return moved


def _taken(folder: Path) -> set[str]:
    if not folder.is_dir():
        return set()
    return {item.name for item in folder.iterdir() if item.name != TRASH_INFO_NAME}


def _split_name(name: str) -> tuple[str, str]:
    if _DOT not in name or name.startswith(_DOT):
        return name, ""
    base, suffix = name.rsplit(_DOT, 1)
    return base, f"{_DOT}{suffix}"
