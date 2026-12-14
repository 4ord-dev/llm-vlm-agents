"""Create and rename mounted files. Delete and trash stay behind an owner grant."""

import json
import shutil
from pathlib import Path

from agent_project.confirm import ConfirmationGate, run_gated
from agent_project.consts import (
    ACTION_OVERWRITE,
    BAK_SUFFIX,
    DELETE_PERMANENT,
    IMAGE_SUFFIXES,
    MAX_FILE_BODY_CHARS,
    ONE_ITEM,
    RESULT_TRASHED,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TEXT_SUFFIXES,
    TOOL_DELETE_FILE,
    TOOL_EMPTY_TRASH,
    TOOL_TRASH_FILE,
    TRASH_INFO_NAME,
    TRASH_MANY_SUBJECT,
    TRASH_MOUNT_VIRTUAL,
    TRASH_ONE_SUBJECT,
    WRITE_MODE_APPEND,
    WRITE_MODE_REPLACE,
    WRITE_TEXT_SUFFIXES,
)
from agent_project.files.ops import OP_DENIED, OP_MISSING, OP_OK, FileOps
from agent_project.files.save import emit_file_changed
from agent_project.files.tree import notify_parents
from agent_project.files.viewer import TrustStore
from agent_project.mounts import Store, StorePathError
from agent_project.policy import PolicyState
from agent_project.results import ToolObservation, observation


def create_file(store: Store, path: str, body: str) -> ToolObservation:
    """Create a new text file at a virtual path. Existing files are left alone."""
    if not body.strip() or len(body) > MAX_FILE_BODY_CHARS:
        return observation(
            STATUS_INVALID,
            f"File body must be 1 to {MAX_FILE_BODY_CHARS} characters.",
        )
    try:
        virtual, host = store.resolve(path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if host.suffix.lower() not in TEXT_SUFFIXES:
        return observation(
            STATUS_INVALID,
            "Create a text file, for example .md or .txt.",
            virtual_path=virtual,
        )
    if host.exists():
        return observation(
            STATUS_ALREADY_EXISTS,
            "That file already exists.",
            virtual_path=virtual,
        )
    host.parent.mkdir(parents=True, exist_ok=True)
    text = body if body.endswith("\n") else body + "\n"
    host.write_text(text, encoding="utf-8")
    notify_parents(virtual)
    return observation(STATUS_OK, "File created.", virtual_path=virtual)


def write_text_file(
    store: Store,
    path: str,
    content: str,
    mode: str,
    gate: ConfirmationGate,
    checks: PolicyState,
) -> ToolObservation:
    """Append to a text file, or replace it after one owner grant (keeps a .bak)."""
    if mode not in (WRITE_MODE_APPEND, WRITE_MODE_REPLACE):
        return observation(STATUS_INVALID, "mode is append or replace.")
    if not content.strip() or len(content) > MAX_FILE_BODY_CHARS:
        return observation(
            STATUS_INVALID,
            f"File body must be 1 to {MAX_FILE_BODY_CHARS} characters.",
        )
    try:
        virtual, host = store.resolve(path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if host.suffix.lower() not in WRITE_TEXT_SUFFIXES:
        return observation(
            STATUS_INVALID,
            "write_text_file changes a .md or .txt file.",
            virtual_path=virtual,
        )
    if not host.is_file():
        return observation(
            STATUS_NOT_FOUND,
            "That file is not in the store.",
            virtual_path=virtual,
        )
    text = content if content.endswith("\n") else f"{content}\n"
    if mode == WRITE_MODE_APPEND:
        host.write_text(host.read_text(encoding="utf-8") + text, encoding="utf-8")
        emit_file_changed(virtual)
        return observation(STATUS_OK, "Text appended.", virtual_path=virtual)
    blocked = checks.sensitive_block()
    if blocked is not None:
        return blocked
    if not gate.is_granted(ACTION_OVERWRITE, virtual):
        return observation(
            STATUS_CONFIRMATION_REQUIRED,
            "Python blocked this replace until the owner confirms.",
            virtual_path=virtual,
        )
    shutil.copy2(host, host.with_name(host.name + BAK_SUFFIX))
    host.write_text(text, encoding="utf-8")
    gate.deny(ACTION_OVERWRITE, virtual)
    emit_file_changed(virtual)
    notify_parents(virtual)
    return observation(STATUS_OK, "Text replaced.", virtual_path=virtual)


def rename_file(store: Store, path: str, new_path: str) -> ToolObservation:
    """Move a mounted file to another virtual path. The destination must be free."""
    try:
        source_virtual, source = store.resolve(path)
        dest_virtual, dest = store.resolve(new_path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if source_virtual == dest_virtual:
        return observation(
            STATUS_INVALID,
            "The new path is the same file.",
            virtual_path=source_virtual,
        )
    if not source.is_file():
        return observation(
            STATUS_NOT_FOUND,
            "That file is not in the store.",
            virtual_path=source_virtual,
        )
    if dest.exists():
        return observation(
            STATUS_ALREADY_EXISTS,
            "A file is already at the new path.",
            virtual_path=dest_virtual,
        )
    dest.parent.mkdir(parents=True, exist_ok=True)
    shutil.move(source, dest)
    notify_parents(source_virtual, dest_virtual)
    return observation(
        STATUS_OK,
        "File renamed.",
        virtual_path=dest_virtual,
        source=source_virtual,
    )


def delete_file(store: Store, path: str, gate: ConfirmationGate) -> ToolObservation:
    """Permanently delete a text or image file, or a folder, after a grant."""
    located = _located(path, store)
    if isinstance(located, ToolObservation):
        return located
    virtual, host = located
    refused = _acceptable(virtual, host)
    if refused is not None:
        return refused
    return run_gated(
        TOOL_DELETE_FILE,
        virtual,
        gate,
        lambda: _finish_delete(store, virtual),
    )


def trash_file(store: Store, path: str, gate: ConfirmationGate) -> ToolObservation:
    """Move a text or image file, or a folder, into /trash after a grant."""
    located = _located(path, store)
    if isinstance(located, ToolObservation):
        return located
    virtual, host = located
    refused = _acceptable(virtual, host)
    if refused is not None:
        return refused
    return run_gated(
        TOOL_TRASH_FILE,
        virtual,
        gate,
        lambda: _finish_trash(store, virtual),
    )


def list_trash(store: Store) -> ToolObservation:
    """Read /trash. The sidecar folder is not listed."""
    try:
        _virtual, host = store.resolve(TRASH_MOUNT_VIRTUAL)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    items: list[dict[str, str | bool]] = []
    if host.is_dir() and not host.is_symlink():
        for child in sorted(host.iterdir(), key=lambda item: item.name.casefold()):
            if child.name == TRASH_INFO_NAME:
                continue
            items.append(
                {
                    "name": child.name,
                    "path": f"{TRASH_MOUNT_VIRTUAL}/{child.name}",
                    "is_dir": child.is_dir() and not child.is_symlink(),
                }
            )
    return observation(
        STATUS_OK,
        "Trash listing.",
        virtual_path=TRASH_MOUNT_VIRTUAL,
        items=items,
        count=len(items),
    )


def empty_trash(store: Store, gate: ConfirmationGate) -> ToolObservation:
    """Permanently empty /trash. The grant names how many items will go."""
    listing = list_trash(store)
    if listing.status != STATUS_OK:
        return listing
    count = _listed_count(listing)
    subject = _count_subject(count)
    return run_gated(
        TOOL_EMPTY_TRASH,
        subject,
        gate,
        lambda: _finish_empty(store, subject),
    )


def _located(path: str, store: Store) -> tuple[str, Path] | ToolObservation:
    try:
        return store.resolve(path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))


def _acceptable(virtual: str, host: Path) -> ToolObservation | None:
    if host.is_symlink():
        return observation(
            STATUS_INVALID,
            "That path is a link.",
            virtual_path=virtual,
        )
    if host.is_dir():
        return None
    if not host.is_file():
        return observation(
            STATUS_NOT_FOUND,
            "That file is not in the store.",
            virtual_path=virtual,
        )
    suffix = host.suffix.lower()
    if suffix in TEXT_SUFFIXES or suffix in IMAGE_SUFFIXES:
        return None
    return observation(
        STATUS_INVALID,
        "Only a text or image file, or a folder, can be removed.",
        virtual_path=virtual,
    )


def _trusted(store: Store, virtual: str) -> FileOps:
    trust = TrustStore()
    trust.trust_file(virtual)
    return FileOps(store, None, trust)


def _finish_delete(store: Store, virtual: str) -> ToolObservation:
    result = _trusted(store, virtual).delete(virtual)
    return _from_op(
        result,
        "Permanently deleted.",
        result_code=DELETE_PERMANENT,
    )


def _finish_trash(store: Store, virtual: str) -> ToolObservation:
    result = _trusted(store, virtual).trash(virtual)
    return _from_op(
        result,
        "Moved to Trash.",
        result_code=RESULT_TRASHED,
        trash=result.path,
    )


def _finish_empty(store: Store, subject: str) -> ToolObservation:
    result = FileOps(store).empty_trash()
    done = _from_op(result, "Trash emptied.", result_code=DELETE_PERMANENT)
    if done.status != STATUS_OK:
        return done
    return observation(
        STATUS_OK,
        "Trash emptied.",
        virtual_path=TRASH_MOUNT_VIRTUAL,
        result=DELETE_PERMANENT,
        count=result.count,
        subject=subject,
    )


def _from_op(
    result: object, message: str, *, result_code: str, trash: str = ""
) -> ToolObservation:
    status = getattr(result, "status", "")
    path = str(getattr(result, "path", "") or "")
    detail = str(getattr(result, "message", "") or "")
    if status in (OP_OK, DELETE_PERMANENT):
        extra: dict[str, str] = {"result": result_code}
        if trash:
            extra["trash"] = trash
        return observation(STATUS_OK, message, virtual_path=path or None, **extra)
    if status == OP_DENIED:
        return observation(STATUS_DENIED, detail, virtual_path=path or None)
    if status == OP_MISSING:
        return observation(STATUS_NOT_FOUND, detail, virtual_path=path or None)
    return observation(
        STATUS_INVALID, detail or "That could not be done.", virtual_path=path or None
    )


def _count_subject(count: int) -> str:
    if count == ONE_ITEM:
        return TRASH_ONE_SUBJECT
    return TRASH_MANY_SUBJECT.format(count=count)


def _listed_count(listing: ToolObservation) -> int:
    payload = json.loads(listing.text)
    count = payload.get("count")
    if isinstance(count, int):
        return count
    return 0
