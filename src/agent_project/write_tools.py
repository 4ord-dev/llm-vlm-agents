"""Reversible note create and sensitive delete. Same functions for agent and MCP."""

import re

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_DELETE,
    DEFAULT_MOUNT_VIRTUAL,
    IMAGE_SUFFIXES,
    MAX_NOTE_BODY_CHARS,
    MAX_NOTE_NAME_CHARS,
    NOTES_DIR_NAME,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TEXT_SUFFIXES,
)
from agent_project.mounts import Store, StorePathError
from agent_project.results import ToolObservation, observation

_NOTE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")


def add_note(store: Store, name: str, body: str) -> ToolObservation:
    """Create a note under /data/notes if that file is not already there."""
    cleaned = name.strip()
    if (
        not cleaned
        or len(cleaned) > MAX_NOTE_NAME_CHARS
        or _NOTE_NAME.fullmatch(cleaned) is None
    ):
        return observation(
            STATUS_INVALID,
            "Note name must be letters, digits, _ or -, and not empty.",
        )
    if not body.strip() or len(body) > MAX_NOTE_BODY_CHARS:
        return observation(
            STATUS_INVALID,
            f"Note body must be 1 to {MAX_NOTE_BODY_CHARS} characters.",
        )

    virtual = f"{DEFAULT_MOUNT_VIRTUAL}/{NOTES_DIR_NAME}/{cleaned}.md"
    try:
        _normalized, host = store.resolve(virtual)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error), virtual_path=virtual)

    if host.exists():
        return observation(
            STATUS_ALREADY_EXISTS,
            "That note already exists.",
            virtual_path=virtual,
        )

    host.parent.mkdir(parents=True, exist_ok=True)
    host.write_text(body.strip() + "\n", encoding="utf-8")
    return observation(STATUS_OK, "Note created.", virtual_path=virtual)


def delete_file(
    store: Store, path: str, gate: ConfirmationGate
) -> ToolObservation:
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
