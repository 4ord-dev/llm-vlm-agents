"""Copy a host image into /data/attachments so the agent stays in the sandbox."""

from pathlib import Path
from uuid import uuid4

from agent_project.consts import (
    ATTACHMENTS_DIR_NAME,
    DEFAULT_MOUNT_VIRTUAL,
    IMAGE_SUFFIXES,
    SESSION_ID_CHARS,
    VIDEO_SUFFIXES,
)
from agent_project.mounts import Store, StorePathError
from agent_project.paths import attachments_host
from agent_project.scope import RuntimeScope

_COPY_NAME_CHARS = SESSION_ID_CHARS


def is_image_path(path: Path) -> bool:
    return path.suffix.lower() in IMAGE_SUFFIXES


def is_video_path(path: Path) -> bool:
    """True for the suffixes extract_frames can open."""
    return path.suffix.lower() in VIDEO_SUFFIXES


def import_host_file(scope: RuntimeScope, host_file: Path) -> str:
    """Copy one file into management /data/attachments. Return the virtual path."""
    source = host_file.expanduser()
    if not source.is_file():
        raise StorePathError("That file does not exist.")
    folder = attachments_host(scope.management_root)
    name = f"{uuid4().hex[:_COPY_NAME_CHARS]}{source.suffix.lower()}"
    dest = folder / name
    dest.write_bytes(source.read_bytes())
    return f"{DEFAULT_MOUNT_VIRTUAL}/{ATTACHMENTS_DIR_NAME}/{name}"


def import_host_image(scope: RuntimeScope, host_file: Path) -> str:
    """Copy one image into management /data/attachments. Return the virtual path."""
    source = host_file.expanduser()
    if not is_image_path(source):
        raise StorePathError("Attach a png, jpg, jpeg, webp, or gif.")
    return import_host_file(scope, source)


def resolve_typed_image(store: Store, raw: str) -> str:
    """Accept a virtual image path the owner typed."""
    virtual, host = store.resolve(raw.strip())
    if not host.is_file() or not is_image_path(host):
        raise StorePathError(f"{virtual} is not an image.")
    return virtual
