"""API keys in the operating-system keychain through the optional `keyring` package.

Without it nothing is stored and callers say the key lives for this session only.
A key never goes into settings.json.
"""

from __future__ import annotations

import importlib
from typing import Any

from agent_project.consts import KEYCHAIN_MODULE, KEYCHAIN_SERVICE


def _backend() -> Any | None:
    try:
        return importlib.import_module(KEYCHAIN_MODULE)
    except Exception:  # noqa: BLE001 - the package is optional
        return None


def read_secret(name: str) -> str:
    """The stored secret, or an empty string when there is none or no keychain."""
    backend = _backend()
    if backend is None:
        return ""
    try:
        return str(backend.get_password(KEYCHAIN_SERVICE, name) or "")
    except Exception:  # noqa: BLE001 - a locked or missing keychain is not fatal
        return ""


def write_secret(name: str, value: str) -> bool:
    """Store or delete a secret. False when it could not be kept."""
    backend = _backend()
    if backend is None:
        return False
    try:
        if value:
            backend.set_password(KEYCHAIN_SERVICE, name, value)
            return True
        _delete(backend, name)
        return True
    except Exception:  # noqa: BLE001 - a locked or missing keychain is not fatal
        return False


def _delete(backend: Any, name: str) -> None:
    try:
        backend.delete_password(KEYCHAIN_SERVICE, name)
    except Exception:  # noqa: BLE001 - nothing to delete
        return
