"""Create and rename mounted files. Delete stays behind an owner grant."""

import shutil

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_DELETE,
    IMAGE_SUFFIXES,
    MAX_FILE_BODY_CHARS,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TEXT_SUFFIXES,
)
from agent_project.mounts import Store, StorePathError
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
    return observation(STATUS_OK, "File created.", virtual_path=virtual)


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
    return observation(STATUS_OK, "File deleted.", virtual_path=virtual)
