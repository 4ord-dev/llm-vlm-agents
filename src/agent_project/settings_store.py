"""Save and restore AppSettings and window state in `settings.json`.

Precedence: `.env` (locks the field, never written) > settings.json > defaults.
API keys go to the OS keychain, never to the JSON file.
"""

from __future__ import annotations

import json
import os
import warnings
from dataclasses import fields
from pathlib import Path
from typing import Any

from agent_project.consts import (
    CAPABILITY_CHOICES,
    GLASS_INTENSITY_MAX,
    GLASS_INTENSITY_MIN,
    KEY_SESSION_ONLY_MESSAGE,
    OLD_MODEL_MAX_TOKENS,
    PROVIDERS,
    SETTINGS_CORRUPT_WARNING,
    SETTINGS_FILE_NAME,
    SETTINGS_SCHEMA,
    SETTINGS_UI_KEY,
    TOKENS_SCHEMA,
    TRANSLUCENCY_AUTO,
    TRANSLUCENCY_OFF,
)
from agent_project.devices.constants import LEVELS
from agent_project.keychain import read_secret, write_secret
from agent_project.mcp_tools import ALL_TOOL_NAMES
from agent_project.paths import global_home
from agent_project.printing.constants import LEVELS as PRINT_LEVELS
from agent_project.settings import AppSettings, MountEntry, _without_reserved

# field -> name of the *_locked flag that .env sets
_FLAG_LOCKS = {
    "provider": "provider_locked",
    "openrouter_model": "openrouter_model_locked",
    "custom_base": "custom_base_locked",
    "custom_model": "custom_model_locked",
    "local_base": "local_base_locked",
    "local_model": "local_model_locked",
}
# secret field -> (keychain name, *_locked flag)
SECRET_FIELDS = {
    "openrouter_key": ("openrouter_key", "openrouter_key_locked"),
    "custom_key": ("custom_key", "custom_key_locked"),
    "local_key": ("local_key", "local_key_locked"),
}
# Bookkeeping fields that are derived from .env, never stored.
DERIVED_FIELDS = frozenset(
    {
        "env_locked",
        "mount_notice",
        *_FLAG_LOCKS.values(),
        *(lock for _, lock in SECRET_FIELDS.values()),
    }
)
_STRING_FIELDS = frozenset(
    {"openrouter_model", "custom_base", "custom_model", "local_base", "local_model"}
)
_CAPABILITY_FIELDS = frozenset({"supports_vision", "supports_tools", "single_action"})
_BOOL_FIELDS = frozenset(
    {
        "allow_interactive",
        "reduce_motion",
        "feature_devices",
        "feature_ports",
        "feature_bluetooth",
    }
)
_INTENSITY_RANGE = range(GLASS_INTENSITY_MIN, GLASS_INTENSITY_MAX + 1)
_NUMBER_FIELDS = {"timeout_s": float, "max_tokens": int, "temperature": float}
TRANSLUCENCY_CHOICES = (TRANSLUCENCY_AUTO, TRANSLUCENCY_OFF)


def persisted_fields() -> list[str]:
    """Every AppSettings field the JSON file can carry."""
    names = [item.name for item in fields(AppSettings)]
    return [name for name in names if name not in DERIVED_FIELDS | set(SECRET_FIELDS)]


def settings_path(root: Path | None = None) -> Path:
    return (root or global_home()) / SETTINGS_FILE_NAME


def read_store(root: Path | None = None) -> dict[str, Any]:
    """The parsed file. A missing file is empty; a corrupt one warns and is empty."""
    path = settings_path(root)
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {}
    except (OSError, ValueError):
        warnings.warn(SETTINGS_CORRUPT_WARNING, stacklevel=2)
        return {}
    if not isinstance(raw, dict):
        warnings.warn(SETTINGS_CORRUPT_WARNING, stacklevel=2)
        return {}
    return raw


def _is_locked(settings: AppSettings, name: str) -> bool:
    if name in settings.env_locked:
        return True
    flag = _FLAG_LOCKS.get(name)
    return bool(flag and getattr(settings, flag))


def _coerce(name: str, value: Any, current: Any) -> Any:
    """The stored value if it is valid for the field, otherwise the current one."""
    if name == "provider":
        return value if value in PROVIDERS else current
    if name == "mcp_exposed_tools":
        listed = isinstance(value, list) and all(
            isinstance(item, str) for item in value
        )
        return sorted(set(value) & ALL_TOOL_NAMES) if listed else current
    if name == "print_permission":
        return value if value in PRINT_LEVELS else current
    if name == "device_permission":
        return value if value in LEVELS else current
    if name == "translucency":
        return value if value in TRANSLUCENCY_CHOICES else current
    if name == "glass_intensity":
        ok = isinstance(value, int) and not isinstance(value, bool)
        return value if ok and value in _INTENSITY_RANGE else current
    if name in _STRING_FIELDS:
        return value if isinstance(value, str) else current
    if name in _CAPABILITY_FIELDS:
        return value if value in CAPABILITY_CHOICES else current
    if name in _BOOL_FIELDS:
        return value if isinstance(value, bool) else current
    if name in _NUMBER_FIELDS:
        return _number(name, value, current)
    return current


def _number(name: str, value: Any, current: Any) -> Any:
    if value is None:
        return None if name == "timeout_s" else current
    if isinstance(value, bool) or not isinstance(value, int | float):
        return current
    return _NUMBER_FIELDS[name](value) if value >= 0 else current


def _stored_mounts(raw: Any) -> list[MountEntry] | None:
    if not isinstance(raw, list):
        return None
    mounts = [
        MountEntry(str(item["virtual"]), str(item["host"]), False)
        for item in raw
        if isinstance(item, dict) and item.get("virtual") and item.get("host")
    ]
    return mounts or None


def apply_store(settings: AppSettings, stored: dict[str, Any]) -> AppSettings:
    """Overlay stored values on `settings` for every field `.env` does not lock."""
    values = stored.get("settings")
    schema = stored.get("schema", 1)
    if isinstance(values, dict):
        for name in persisted_fields():
            if name == "mounts" or name not in values or _is_locked(settings, name):
                continue
            if _is_old_default(name, values[name], schema):
                continue
            setattr(
                settings, name, _coerce(name, values[name], getattr(settings, name))
            )
        _apply_mounts(settings, values.get("mounts"))
    for name, (keychain_name, lock) in SECRET_FIELDS.items():
        if getattr(settings, lock) or getattr(settings, name):
            continue
        setattr(settings, name, read_secret(keychain_name))
    return settings


def _is_old_default(name: str, value: Any, schema: Any) -> bool:
    """Schema 1 saved the old 1024-token default; it moves to the new default."""
    old_schema = isinstance(schema, int) and schema < TOKENS_SCHEMA
    return name == "max_tokens" and old_schema and value == OLD_MODEL_MAX_TOKENS


def _apply_mounts(settings: AppSettings, raw: Any) -> None:
    extra = _stored_mounts(raw)
    if extra is None:
        return
    kept, notice = _without_reserved(extra)
    if notice:
        settings.mount_notice = " ".join(
            part for part in (settings.mount_notice, notice) if part
        )
    if not kept:
        return
    locked = [item for item in settings.mounts if item.locked]
    if locked:
        taken = {item.virtual for item in locked}
        settings.mounts = locked + [item for item in kept if item.virtual not in taken]
        return
    settings.mounts = kept


def _json_value(name: str, settings: AppSettings) -> Any:
    if name == "mounts":
        return [
            {"virtual": item.virtual, "host": item.host}
            for item in settings.mounts
            if not item.locked
        ]
    return getattr(settings, name)


def save_settings(
    settings: AppSettings,
    ui: dict[str, Any] | None = None,
    root: Path | None = None,
) -> str:
    """Write the file atomically. Returns a notice when a key stayed in memory only."""
    existing = read_store_quiet(root)
    stored = {
        name: _json_value(name, settings)
        for name in persisted_fields()
        if not _is_locked(settings, name)
    }
    if not any(item.locked for item in settings.mounts):
        stored["mounts"] = _json_value("mounts", settings)
    payload = {
        "schema": SETTINGS_SCHEMA,
        "settings": stored,
        SETTINGS_UI_KEY: ui if ui is not None else existing.get(SETTINGS_UI_KEY, {}),
    }
    path = settings_path(root)
    temp = path.with_name(path.name + ".tmp")
    temp.write_text(json.dumps(payload, indent=2, sort_keys=True), encoding="utf-8")
    os.replace(temp, path)
    return _save_secrets(settings)


def _save_secrets(settings: AppSettings) -> str:
    kept_in_memory = False
    for name, (keychain_name, lock) in SECRET_FIELDS.items():
        if getattr(settings, lock):
            continue
        value = str(getattr(settings, name))
        if not write_secret(keychain_name, value) and value:
            kept_in_memory = True
    return KEY_SESSION_ONLY_MESSAGE if kept_in_memory else ""


def read_store_quiet(root: Path | None = None) -> dict[str, Any]:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return read_store(root)


def load_ui(root: Path | None = None) -> dict[str, Any]:
    """Window and panel state saved last time."""
    ui = read_store_quiet(root).get(SETTINGS_UI_KEY)
    return ui if isinstance(ui, dict) else {}


def save_ui(
    updates: dict[str, Any], settings: AppSettings, root: Path | None = None
) -> None:
    """Merge `updates` into the stored UI state and write everything again."""
    ui = {**load_ui(root), **updates}
    save_settings(settings, ui, root)
