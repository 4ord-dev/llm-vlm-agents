"""Virtual ids and UUID helpers."""

from __future__ import annotations

import hashlib
import re

from agent_project.bluetooth.constants import (
    BAD_UUID,
    BASE_UUID_SUFFIX,
    ID_HASH_CHARS,
    ID_PREFIX,
    SHORT_UUID_CHARS,
)

_FULL = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
_SHORT = re.compile(rf"^[0-9a-f]{{{SHORT_UUID_CHARS}}}$")


def device_id(address: str) -> str:
    """A stable id that does not reveal the platform address."""
    digest = hashlib.sha1(address.encode()).hexdigest()[:ID_HASH_CHARS]
    return f"{ID_PREFIX}{digest}"


def normalize_uuid(text: str) -> str:
    """A 4-digit short UUID or a full UUID, lower-cased and expanded."""
    value = text.strip().lower()
    if _SHORT.match(value):
        return f"0000{value}{BASE_UUID_SUFFIX}"
    if not _FULL.match(value):
        raise ValueError(BAD_UUID)
    return value
