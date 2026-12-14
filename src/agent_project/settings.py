"""Runtime settings. Values present in .env stay locked in the TUI."""

import os
from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import dotenv_values

from agent_project.consts import (
    CAPABILITY_AUTO,
    CAPABILITY_CHOICES,
    CAPABILITY_NO,
    CAPABILITY_YES,
    DEFAULT_MODEL_NAME,
    DEFAULT_MOUNT_HOST_NAME,
    DEFAULT_MOUNT_VIRTUAL,
    ENV_FILE_NAME,
    GLASS_INTENSITY_DEFAULT,
    LOCAL_DEFAULT_BASE,
    LOCAL_EMPTY_API_KEY,
    LOCAL_MODEL_TIMEOUT_S,
    MODEL_MAX_TOKENS,
    MODEL_TEMPERATURE,
    MODEL_TIMEOUT_S,
    NOTES_DIR_NAME,
    NOTES_MOUNT_VIRTUAL,
    OPENROUTER_BASE_URL,
    PROVIDER_CUSTOM,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
    PROVIDERS,
    RESERVED_VIRTUAL_ROOTS,
    TRANSLUCENCY_AUTO,
    TRANSLUCENCY_OFF,
    TRASH_DIR_NAME,
    TRASH_MOUNT_VIRTUAL,
)
from agent_project.devices.constants import LEVEL_DEFAULT
from agent_project.llm import ModelProfile, OpenAICompatClient
from agent_project.mounts import (
    Mount,
    Store,
    StorePathError,
    is_reserved_mount,
    normalize_virtual_path,
    reserved_mount_message,
)
from agent_project.paths import global_home
from agent_project.printing.constants import LEVEL_DEFAULT as PRINT_LEVEL_DEFAULT

_KEY_OPENROUTER = "OPENROUTER_API_KEY"
_KEY_MODEL = "MODEL_NAME"
_KEY_PROVIDER = "API_PROVIDER"
_KEY_CUSTOM_BASE = "CUSTOM_API_BASE"
_KEY_CUSTOM_KEY = "CUSTOM_API_KEY"
_KEY_CUSTOM_MODEL = "CUSTOM_MODEL"
_KEY_LOCAL_BASE = "LOCAL_API_BASE"
_KEY_LOCAL_KEY = "LOCAL_API_KEY"
_KEY_LOCAL_MODEL = "LOCAL_MODEL"
_KEY_MOUNTS = "MOUNTS"
_KEY_TIMEOUT = "MODEL_TIMEOUT_S"
_KEY_MAX_TOKENS = "MODEL_MAX_TOKENS"
_KEY_TEMPERATURE = "MODEL_TEMPERATURE"
_KEY_VISION = "MODEL_SUPPORTS_VISION"
_KEY_TOOLS = "MODEL_SUPPORTS_TOOLS"
_KEY_INTERACTIVE = "ALLOW_INTERACTIVE"
_KEY_SINGLE_ACTION = "SINGLE_ACTION"
_KEY_TRANSLUCENCY = "TRANSLUCENCY"
_OPTION_KEYS = {
    "timeout_s": _KEY_TIMEOUT,
    "max_tokens": _KEY_MAX_TOKENS,
    "temperature": _KEY_TEMPERATURE,
    "supports_vision": _KEY_VISION,
    "supports_tools": _KEY_TOOLS,
    "allow_interactive": _KEY_INTERACTIVE,
    "single_action": _KEY_SINGLE_ACTION,
    "translucency": _KEY_TRANSLUCENCY,
}
_LOCKED_MOUNT = "That mount is set in .env and cannot be changed."


@dataclass
class MountEntry:
    """One virtual root and the host folder behind it."""

    virtual: str
    host: str
    locked: bool = False


@dataclass
class AppSettings:
    """What the TUI and the CLI use for the model and the mounts."""

    provider: str
    provider_locked: bool
    openrouter_key: str
    openrouter_key_locked: bool
    openrouter_model: str
    openrouter_model_locked: bool
    custom_base: str
    custom_base_locked: bool
    custom_key: str
    custom_key_locked: bool
    custom_model: str
    custom_model_locked: bool
    local_base: str
    local_base_locked: bool
    local_key: str
    local_key_locked: bool
    local_model: str
    local_model_locked: bool
    mounts: list[MountEntry]
    timeout_s: float | None = None
    max_tokens: int = MODEL_MAX_TOKENS
    temperature: float = MODEL_TEMPERATURE
    supports_vision: str = CAPABILITY_AUTO
    supports_tools: str = CAPABILITY_AUTO
    allow_interactive: bool = False
    single_action: str = CAPABILITY_AUTO
    translucency: str = TRANSLUCENCY_AUTO
    glass_intensity: int = GLASS_INTENSITY_DEFAULT
    reduce_motion: bool = False
    feature_devices: bool = False
    device_permission: str = LEVEL_DEFAULT
    feature_ports: bool = False
    feature_bluetooth: bool = False
    print_permission: str = PRINT_LEVEL_DEFAULT
    mcp_exposed_tools: list[str] | None = None
    env_locked: frozenset[str] = frozenset()
    mount_notice: str = ""


def load_settings(
    env_path: Path | None = None,
    project_root: Path | None = None,
) -> AppSettings:
    """Read .env. A non-empty value there locks that field."""
    root = project_root or Path.cwd()
    path = env_path or (root / ENV_FILE_NAME)
    storage = root if project_root is not None else global_home()
    file_values = {
        key: value
        for key, value in dotenv_values(path).items()
        if key and value and str(value).strip()
    }
    provider = _provider(file_values.get(_KEY_PROVIDER, ""))
    mounts, notice = _mounts_from_file(file_values.get(_KEY_MOUNTS, ""), storage)
    settings = AppSettings(
        provider=provider,
        provider_locked=_KEY_PROVIDER in file_values,
        openrouter_key=file_values.get(_KEY_OPENROUTER, ""),
        openrouter_key_locked=_KEY_OPENROUTER in file_values,
        openrouter_model=file_values.get(_KEY_MODEL, DEFAULT_MODEL_NAME),
        openrouter_model_locked=_KEY_MODEL in file_values,
        custom_base=file_values.get(_KEY_CUSTOM_BASE, ""),
        custom_base_locked=_KEY_CUSTOM_BASE in file_values,
        custom_key=file_values.get(_KEY_CUSTOM_KEY, ""),
        custom_key_locked=_KEY_CUSTOM_KEY in file_values,
        custom_model=file_values.get(_KEY_CUSTOM_MODEL, ""),
        custom_model_locked=_KEY_CUSTOM_MODEL in file_values,
        local_base=file_values.get(_KEY_LOCAL_BASE, LOCAL_DEFAULT_BASE),
        local_base_locked=_KEY_LOCAL_BASE in file_values,
        local_key=file_values.get(_KEY_LOCAL_KEY, ""),
        local_key_locked=_KEY_LOCAL_KEY in file_values,
        local_model=file_values.get(_KEY_LOCAL_MODEL, ""),
        local_model_locked=_KEY_LOCAL_MODEL in file_values,
        mounts=mounts,
        mount_notice=notice,
        timeout_s=_number(_option(file_values, _KEY_TIMEOUT), float, None),
        max_tokens=_number(
            _option(file_values, _KEY_MAX_TOKENS), int, MODEL_MAX_TOKENS
        ),
        temperature=_number(
            _option(file_values, _KEY_TEMPERATURE), float, MODEL_TEMPERATURE
        ),
        supports_vision=_capability(_option(file_values, _KEY_VISION)),
        supports_tools=_capability(_option(file_values, _KEY_TOOLS)),
        allow_interactive=_capability(_option(file_values, _KEY_INTERACTIVE))
        == CAPABILITY_YES,
        single_action=_capability(_option(file_values, _KEY_SINGLE_ACTION)),
        translucency=_translucency(_option(file_values, _KEY_TRANSLUCENCY)),
        env_locked=frozenset(
            name for name, key in _OPTION_KEYS.items() if _option(file_values, key)
        ),
    )
    from agent_project.settings_store import apply_store, read_store

    return apply_store(settings, read_store(storage))


def copy_settings(settings: AppSettings) -> AppSettings:
    exposed = settings.mcp_exposed_tools
    return replace(
        settings,
        mounts=[replace(item) for item in settings.mounts],
        mcp_exposed_tools=None if exposed is None else list(exposed),
    )


def validate_settings(settings: AppSettings) -> str | None:
    """Return an owner-facing error, or None when the settings can be used."""
    if settings.provider not in PROVIDERS:
        return "Choose OpenRouter, Custom, or Local."
    if not settings.mounts:
        return "Add at least one mount."
    for item in settings.mounts:
        if not Path(item.host).is_dir():
            return f"{item.virtual} host folder is missing."
    if settings.provider == PROVIDER_OPENROUTER:
        if not settings.openrouter_key.strip():
            return "OpenRouter needs an API key."
        if not settings.openrouter_model.strip():
            return "OpenRouter needs a model."
        return None
    if settings.provider == PROVIDER_CUSTOM:
        if not settings.custom_base.strip():
            return "Custom needs an API base URL."
        if not settings.custom_key.strip():
            return "Custom needs an API key."
        if not settings.custom_model.strip():
            return "Custom needs a model."
        return None
    if not settings.local_base.strip():
        return "Local needs an API base URL."
    if not settings.local_model.strip():
        return "Local needs a model name."
    return None


def endpoint_of(settings: AppSettings) -> tuple[str, str, str]:
    """Return (base URL, API key, model) for the selected provider."""
    if settings.provider == PROVIDER_OPENROUTER:
        return (
            OPENROUTER_BASE_URL,
            settings.openrouter_key.strip(),
            settings.openrouter_model.strip(),
        )
    if settings.provider == PROVIDER_CUSTOM:
        return (
            settings.custom_base.strip(),
            settings.custom_key.strip(),
            settings.custom_model.strip(),
        )
    return (
        settings.local_base.strip(),
        settings.local_key.strip() or LOCAL_EMPTY_API_KEY,
        settings.local_model.strip(),
    )


def profile_from_settings(settings: AppSettings) -> ModelProfile:
    """Capability flags: openrouter assumes yes; custom/local honour overrides."""
    return ModelProfile(
        supports_tools=settings.supports_tools != CAPABILITY_NO,
        supports_vision=settings.supports_vision != CAPABILITY_NO,
    )


def client_from_settings(settings: AppSettings) -> OpenAICompatClient:
    """Build the chat client for the selected provider."""
    error = validate_settings(settings)
    if error:
        raise ValueError(error)
    base, key, model = endpoint_of(settings)
    timeout = settings.timeout_s
    if timeout is None:
        timeout = (
            LOCAL_MODEL_TIMEOUT_S
            if settings.provider == PROVIDER_LOCAL
            else MODEL_TIMEOUT_S
        )
    return OpenAICompatClient(
        model=model,
        api_key=key,
        base_url=base,
        provider=settings.provider,
        timeout=timeout,
        max_tokens=settings.max_tokens,
        temperature=settings.temperature,
        profile=profile_from_settings(settings),
    )


def store_from_settings(settings: AppSettings) -> Store:
    mounts = []
    hidden: list[Path] = []
    for item in settings.mounts:
        host = Path(item.host)
        if not host.is_dir():
            raise StorePathError(f"{item.virtual} host folder is missing.")
        mounts.append(Mount(item.virtual, host))
        if item.virtual in RESERVED_VIRTUAL_ROOTS:
            hidden.append(host.resolve().parent)
    store = Store(mounts, hidden_roots=hidden)
    from agent_project.files.trash import migrate_legacy_trash

    migrate_legacy_trash(store)
    return store


def add_mount(settings: AppSettings, virtual: str, host: str) -> str | None:
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError as error:
        return str(error)
    if is_reserved_mount(cleaned):
        return reserved_mount_message(cleaned)
    if any(item.virtual == cleaned for item in settings.mounts):
        return "That mount already exists."
    folder = _host_dir(host)
    if folder is None:
        return "The host folder must already exist."
    settings.mounts.append(MountEntry(cleaned, str(folder), False))
    return None


def update_mount(
    settings: AppSettings, current: str, virtual: str, host: str
) -> str | None:
    try:
        current_virtual = normalize_virtual_path(current)
        cleaned = normalize_virtual_path(virtual)
    except StorePathError as error:
        return str(error)
    for index, item in enumerate(settings.mounts):
        if item.virtual != current_virtual:
            continue
        if item.locked:
            return _LOCKED_MOUNT
        if is_reserved_mount(cleaned):
            return reserved_mount_message(cleaned)
        if any(
            other.virtual == cleaned and other is not item for other in settings.mounts
        ):
            return "That mount already exists."
        folder = _host_dir(host)
        if folder is None:
            return "The host folder must already exist."
        settings.mounts[index] = MountEntry(cleaned, str(folder), False)
        return None
    return "That mount is not in the list."


def remove_mount(settings: AppSettings, virtual: str) -> str | None:
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError as error:
        return str(error)
    for index, item in enumerate(settings.mounts):
        if item.virtual != cleaned:
            continue
        if item.locked:
            return _LOCKED_MOUNT
        if len(settings.mounts) == 1:
            return "At least one mount is required."
        del settings.mounts[index]
        return None
    return "That mount is not in the list."


def _provider(raw: str) -> str:
    cleaned = raw.strip().casefold()
    if cleaned in PROVIDERS:
        return cleaned
    return PROVIDER_OPENROUTER


def _mounts_from_file(raw: str, root: Path) -> tuple[list[MountEntry], str]:
    if not raw.strip():
        return _default_mounts(root), ""
    entries: list[MountEntry] = []
    for piece in raw.split(";"):
        virtual, separator, host = piece.strip().partition("=")
        if not separator or not virtual.strip() or not host.strip():
            continue
        try:
            cleaned = normalize_virtual_path(virtual)
        except StorePathError:
            continue
        entries.append(MountEntry(cleaned, str(Path(host.strip()).expanduser()), True))
    kept, notice = _without_reserved(entries)
    if kept:
        return kept, notice
    return _default_mounts(root), notice


def _without_reserved(entries: list[MountEntry]) -> tuple[list[MountEntry], str]:
    kept = [item for item in entries if not is_reserved_mount(item.virtual)]
    skipped = [item.virtual for item in entries if is_reserved_mount(item.virtual)]
    notice = " ".join(
        f"Skipped mount {name}: reserved for devices." for name in skipped
    )
    return kept, notice


def _default_mounts(root: Path) -> list[MountEntry]:
    data = root / DEFAULT_MOUNT_HOST_NAME
    notes = root / NOTES_DIR_NAME
    trash = root / TRASH_DIR_NAME
    data.mkdir(parents=True, exist_ok=True)
    notes.mkdir(parents=True, exist_ok=True)
    trash.mkdir(parents=True, exist_ok=True)
    return [
        MountEntry(DEFAULT_MOUNT_VIRTUAL, str(data.resolve()), False),
        MountEntry(NOTES_MOUNT_VIRTUAL, str(notes.resolve()), False),
        MountEntry(TRASH_MOUNT_VIRTUAL, str(trash.resolve()), False),
    ]


def _host_dir(host: str) -> Path | None:
    folder = Path(host).expanduser()
    if not folder.is_dir():
        return None
    return folder.resolve()


def _option(file_values: dict[str, str | None], key: str) -> str:
    return str(file_values.get(key) or os.getenv(key) or "").strip()


def _number(raw: str, kind: type, default):
    try:
        value = kind(raw)
    except ValueError:
        return default
    return value if value >= 0 else default


def _capability(raw: str) -> str:
    cleaned = raw.casefold()
    if cleaned in ("1", "true", "on"):
        return CAPABILITY_YES
    if cleaned in ("0", "false", "off"):
        return CAPABILITY_NO
    return cleaned if cleaned in CAPABILITY_CHOICES else CAPABILITY_AUTO


def _translucency(raw: str) -> str:
    return TRANSLUCENCY_OFF if _capability(raw) == CAPABILITY_NO else TRANSLUCENCY_AUTO
