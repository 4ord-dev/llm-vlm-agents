"""Turn a virtual path from a chip into something the desktop can open."""

import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from agent_project.consts import (
    CORPUS_VIRTUAL_ROOT,
    OPEN_LEADING_PUNCTUATION,
    OPEN_NOT_FOUND_MESSAGE,
    OPEN_TRAILING_PUNCTUATION,
)
from agent_project.mounts import Store, StorePathError
from agent_project.rag.index import default_corpus_dir

_LINE_SUFFIX = re.compile(r"(:\d+){1,2}$|#L\d+$")


class OpenTargetError(ValueError):
    """The path is not something a chip may open. The message is for the owner."""


@dataclass(frozen=True)
class OpenTarget:
    virtual: str
    host: Path
    kind: Literal["file", "dir"]


def clean_virtual(text: str) -> str:
    """Strip quotes, backticks, trailing punctuation and a `:line` suffix."""
    cleaned = text.strip().lstrip(OPEN_LEADING_PUNCTUATION)
    previous = None
    while previous != cleaned:
        previous = cleaned
        cleaned = cleaned.rstrip(OPEN_TRAILING_PUNCTUATION)
        cleaned = _LINE_SUFFIX.sub("", cleaned)
    return cleaned


def resolve_for_open(store: Store, virtual: str) -> OpenTarget:
    """Map a virtual path to an existing host file or folder, or raise."""
    cleaned = clean_virtual(virtual)
    missing = OpenTargetError(OPEN_NOT_FOUND_MESSAGE.format(virtual=cleaned or virtual))
    if any(part.startswith(".") for part in cleaned.split("/") if part):
        raise missing
    host = _corpus_host(cleaned)
    if host is None:
        try:
            _path, host = store.resolve(cleaned)
        except StorePathError as error:
            raise missing from error
    if host.is_dir():
        return OpenTarget(cleaned, host, "dir")
    if host.is_file():
        return OpenTarget(cleaned, host, "file")
    raise missing


def reveal_command(host: Path, platform: str = sys.platform) -> list[str] | None:
    """Command that selects `host` in the file manager, or None to open its folder."""
    if platform == "darwin":
        return ["open", "-R", str(host)]
    if platform.startswith("win"):
        return ["explorer", f"/select,{host}"]
    return None


def _corpus_host(virtual: str) -> Path | None:
    root = default_corpus_dir().resolve()
    if virtual == CORPUS_VIRTUAL_ROOT:
        return root
    prefix = CORPUS_VIRTUAL_ROOT + "/"
    if not virtual.startswith(prefix):
        return None
    host = (root / virtual[len(prefix) :]).resolve()
    return host if host.is_relative_to(root) else None
