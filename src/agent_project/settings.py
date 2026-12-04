"""Runtime settings. Values present in .env stay locked in the TUI."""

from dataclasses import dataclass, replace
from pathlib import Path

from dotenv import dotenv_values

from agent_project.consts import (
    DEFAULT_MODEL_NAME,
    DEFAULT_MOUNT_HOST_NAME,
    DEFAULT_MOUNT_VIRTUAL,
    ENV_FILE_NAME,
    LOCAL_DEFAULT_BASE,
    LOCAL_EMPTY_API_KEY,
    NOTES_DIR_NAME,
    NOTES_MOUNT_VIRTUAL,
    OPENROUTER_BASE_URL,
    PROVIDER_CUSTOM,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
    PROVIDERS,
    RESERVED_VIRTUAL_ROOTS,
)
from agent_project.llm import OpenRouterClient
from agent_project.mounts import Mount, Store, StorePathError, normalize_virtual_path
from agent_project.paths import global_home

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
    mounts = _mounts_from_file(file_values.get(_KEY_MOUNTS, ""), storage)
    return AppSettings(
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
    )


def copy_settings(settings: AppSettings) -> AppSettings:
    return replace(settings, mounts=[replace(item) for item in settings.mounts])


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


def client_from_settings(settings: AppSettings) -> OpenRouterClient:
    """Build the chat client for the selected provider."""
    error = validate_settings(settings)
    if error:
        raise ValueError(error)
    if settings.provider == PROVIDER_OPENROUTER:
        return OpenRouterClient(
            model=settings.openrouter_model.strip(),
            api_key=settings.openrouter_key.strip(),
            base_url=OPENROUTER_BASE_URL,
            provider=PROVIDER_OPENROUTER,
        )
    if settings.provider == PROVIDER_CUSTOM:
        return OpenRouterClient(
            model=settings.custom_model.strip(),
            api_key=settings.custom_key.strip(),
            base_url=settings.custom_base.strip(),
            provider=PROVIDER_CUSTOM,
        )
    key = settings.local_key.strip() or LOCAL_EMPTY_API_KEY
    return OpenRouterClient(
        model=settings.local_model.strip(),
        api_key=key,
        base_url=settings.local_base.strip(),
        provider=PROVIDER_LOCAL,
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
    return Store(mounts, hidden_roots=hidden)


def add_mount(settings: AppSettings, virtual: str, host: str) -> str | None:
    try:
        cleaned = normalize_virtual_path(virtual)
    except StorePathError as error:
        return str(error)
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


def _mounts_from_file(raw: str, root: Path) -> list[MountEntry]:
    if not raw.strip():
        return _default_mounts(root)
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
    if entries:
        return entries
    return _default_mounts(root)


def _default_mounts(root: Path) -> list[MountEntry]:
    data = root / DEFAULT_MOUNT_HOST_NAME
    notes = root / NOTES_DIR_NAME
    data.mkdir(parents=True, exist_ok=True)
    notes.mkdir(parents=True, exist_ok=True)
    return [
        MountEntry(DEFAULT_MOUNT_VIRTUAL, str(data.resolve()), False),
        MountEntry(NOTES_MOUNT_VIRTUAL, str(notes.resolve()), False),
    ]


def _host_dir(host: str) -> Path | None:
    folder = Path(host).expanduser()
    if not folder.is_dir():
        return None
    return folder.resolve()
