"""Fixed Agentic home folders. The process recreates them if they are missing."""

import os
from pathlib import Path

from agent_project.consts import (
    AGENTIC_HOME_ENV,
    APP_DIR_NAME,
    ATTACHMENTS_DIR_NAME,
    DEFAULT_MOUNT_HOST_NAME,
    MCP_CATALOG_FILE_NAME,
    NOTES_DIR_NAME,
    SESSIONS_DIR_NAME,
    TRACES_DIR_NAME,
    TRASH_DIR_NAME,
)


def agentic_home() -> Path:
    """Global config root: $AGENTIC_HOME or ~/.agentic."""
    raw = os.environ.get(AGENTIC_HOME_ENV, "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path.home() / APP_DIR_NAME).resolve()


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path


def ensure_agentic_tree(root: Path) -> Path:
    """Create data, notes, traces/sessions, and attachments under one config root."""
    ensure_dir(root)
    ensure_dir(root / DEFAULT_MOUNT_HOST_NAME)
    ensure_dir(root / NOTES_DIR_NAME)
    ensure_dir(root / TRASH_DIR_NAME)
    ensure_dir(root / DEFAULT_MOUNT_HOST_NAME / ATTACHMENTS_DIR_NAME)
    ensure_dir(root / TRACES_DIR_NAME / SESSIONS_DIR_NAME)
    catalog = root / MCP_CATALOG_FILE_NAME
    if not catalog.is_file():
        catalog.write_text("[]\n", encoding="utf-8")
    return root


def global_home() -> Path:
    return ensure_agentic_tree(agentic_home())


def data_host(root: Path) -> Path:
    return ensure_dir(root / DEFAULT_MOUNT_HOST_NAME)


def notes_host(root: Path) -> Path:
    return ensure_dir(root / NOTES_DIR_NAME)


def trash_host(root: Path) -> Path:
    """The workspace trash folder. One per management root, beside data and notes."""
    return ensure_dir(root / TRASH_DIR_NAME)


def attachments_host(root: Path) -> Path:
    return ensure_dir(data_host(root) / ATTACHMENTS_DIR_NAME)


def sessions_root(root: Path) -> Path:
    ensure_agentic_tree(root)
    return root


def catalog_file(root: Path) -> Path:
    ensure_agentic_tree(root)
    return root / MCP_CATALOG_FILE_NAME
