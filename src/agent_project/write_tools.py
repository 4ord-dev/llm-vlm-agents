"""Create and rename mounted files. Delete stays behind an owner grant."""

import shutil

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_DELETE,
    ACTION_OVERWRITE,
    BAK_SUFFIX,
    IMAGE_SUFFIXES,
    MAX_FILE_BODY_CHARS,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TEXT_SUFFIXES,
    WRITE_MODE_APPEND,
    WRITE_MODE_REPLACE,
    WRITE_TEXT_SUFFIXES,
)
from agent_project.files.save import emit_file_changed
from agent_project.files.tree import notify_parents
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
    """Delete a mounted file only after Python has a real owner grant."""
    try:
        virtual, host = store.resolve(path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))

    if not host.is_file():
        return observation(
            STATUS_NOT_FOUND, "That file is not in the store.", virtual_path=virtual
        )
    suffix = host.suffix.lower()
    if suffix not in TEXT_SUFFIXES and suffix not in IMAGE_SUFFIXES:
        return observation(
            STATUS_INVALID,
            "Only mounted text or image files may be deleted.",
            virtual_path=virtual,
        )
    if not gate.is_granted(ACTION_DELETE, virtual):
        return observation(
            STATUS_CONFIRMATION_REQUIRED,
            "Python blocked this delete until the owner confirms.",
            virtual_path=virtual,
        )

    host.unlink()
    gate.deny(ACTION_DELETE, virtual)
    notify_parents(virtual)
    return observation(STATUS_OK, "File deleted.", virtual_path=virtual)
