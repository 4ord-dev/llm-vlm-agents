"""settings.json: every field round-trips, .env wins, keys never reach the file."""

import json
from dataclasses import fields
from pathlib import Path

import pytest

from agent_project import keychain, settings_store
from agent_project.consts import (
    CAPABILITY_NO,
    CAPABILITY_YES,
    KEY_SESSION_ONLY_MESSAGE,
    MODEL_MAX_TOKENS,
    OLD_MODEL_MAX_TOKENS,
    PROVIDER_LOCAL,
    SETTINGS_SCHEMA,
    TRANSLUCENCY_OFF,
)
from agent_project.settings import AppSettings, MountEntry, load_settings
from agent_project.settings_store import (
    DERIVED_FIELDS,
    SECRET_FIELDS,
    load_ui,
    persisted_fields,
    read_store,
    save_settings,
    save_ui,
    settings_path,
)

CHANGED = {
    "provider": PROVIDER_LOCAL,
    "openrouter_model": "vendor/other-model",
    "custom_base": "http://example.test/v1",
    "custom_model": "custom-m",
    "local_base": "http://127.0.0.1:9999/v1",
    "local_model": "local-m",
    "timeout_s": 12.5,
    "max_tokens": 777,
    "temperature": 0.7,
    "supports_vision": CAPABILITY_NO,
    "supports_tools": CAPABILITY_YES,
    "allow_interactive": True,
    "single_action": CAPABILITY_YES,
    "translucency": TRANSLUCENCY_OFF,
    "glass_intensity": 40,
    "reduce_motion": True,
    "feature_devices": True,
    "device_permission": "trusted",
    "feature_ports": True,
    "feature_bluetooth": True,
    "print_permission": "never",
    "mcp_exposed_tools": ["list_store", "read_file"],
}
ENV_NAMES = (
    "API_PROVIDER MODEL_NAME CUSTOM_API_BASE CUSTOM_MODEL LOCAL_API_BASE LOCAL_MODEL "
    "MODEL_TIMEOUT_S MODEL_MAX_TOKENS MODEL_TEMPERATURE MODEL_SUPPORTS_VISION "
    "MODEL_SUPPORTS_TOOLS ALLOW_INTERACTIVE SINGLE_ACTION TRANSLUCENCY MOUNTS"
).split()


class FakeKeychain:
    def __init__(self) -> None:
        self.items: dict[str, str] = {}

    def get_password(self, _service: str, name: str) -> str | None:
        return self.items.get(name)

    def set_password(self, _service: str, name: str, value: str) -> None:
        self.items[name] = value

    def delete_password(self, _service: str, name: str) -> None:
        self.items.pop(name, None)


@pytest.fixture(autouse=True)
def clean_env(monkeypatch):
    for name in ENV_NAMES:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(keychain, "_backend", lambda: None)


@pytest.fixture
def root(tmp_path: Path) -> Path:
    return tmp_path / "root"


def _load(root: Path, env: Path | None = None) -> AppSettings:
    root.mkdir(exist_ok=True)
    return load_settings(env_path=env or root / "no.env", project_root=root)


def test_every_field_is_persisted_or_accounted_for() -> None:
    names = {item.name for item in fields(AppSettings)}
    accounted = set(persisted_fields()) | set(SECRET_FIELDS) | DERIVED_FIELDS
    assert names == accounted
    assert set(CHANGED) | {"mounts"} == set(persisted_fields())


@pytest.mark.parametrize("name", sorted(CHANGED))
def test_field_round_trips(root: Path, name: str) -> None:
    settings = _load(root)
    setattr(settings, name, CHANGED[name])
    save_settings(settings, root=root)
    assert getattr(_load(root), name) == CHANGED[name]


def test_mounts_round_trip(root: Path, tmp_path: Path) -> None:
    settings = _load(root)
    extra = tmp_path / "extra"
    extra.mkdir()
    settings.mounts.append(MountEntry("/extra", str(extra), False))
    save_settings(settings, root=root)
    loaded = _load(root)
    assert [item.virtual for item in loaded.mounts] == [
        item.virtual for item in settings.mounts
    ]


def test_env_locked_field_is_not_written_or_overridden(
    root: Path, tmp_path: Path
) -> None:
    env = tmp_path / ".env"
    env.write_text("MODEL_NAME=locked/model\nMODEL_MAX_TOKENS=111\n", encoding="utf-8")
    settings = _load(root, env)
    settings.openrouter_model = "typed/in/gui"
    settings.max_tokens = 999
    save_settings(settings, root=root)
    stored = json.loads(settings_path(root).read_text(encoding="utf-8"))["settings"]
    assert "openrouter_model" not in stored
    assert "max_tokens" not in stored
    again = _load(root, env)
    assert again.openrouter_model == "locked/model"
    assert again.max_tokens == 111


def test_keys_never_appear_in_the_json(root: Path, monkeypatch) -> None:
    fake = FakeKeychain()
    monkeypatch.setattr(keychain, "_backend", lambda: fake)
    settings = _load(root)
    settings.openrouter_key = "sk-or-secret-value"
    settings.custom_key = "custom-secret-value"
    settings.local_key = "local-secret-value"
    notice = save_settings(settings, root=root)
    text = settings_path(root).read_text(encoding="utf-8")
    assert "secret-value" not in text
    assert notice == ""
    assert _load(root).openrouter_key == "sk-or-secret-value"


def test_without_a_keychain_the_key_stays_in_memory(root: Path) -> None:
    settings = _load(root)
    settings.openrouter_key = "sk-or-secret-value"
    notice = save_settings(settings, root=root)
    assert notice == KEY_SESSION_ONLY_MESSAGE
    assert "secret-value" not in settings_path(root).read_text(encoding="utf-8")
    assert _load(root).openrouter_key == ""


def test_corrupt_file_gives_defaults_and_is_kept_until_next_save(root: Path) -> None:
    root.mkdir()
    path = settings_path(root)
    path.write_text("{not json", encoding="utf-8")
    with pytest.warns(UserWarning):
        settings = _load(root)
    assert settings.max_tokens != CHANGED["max_tokens"]
    assert path.read_text(encoding="utf-8") == "{not json"
    save_settings(settings, root=root)
    assert read_store(root)["schema"] == SETTINGS_SCHEMA


def test_invalid_stored_values_fall_back(root: Path) -> None:
    root.mkdir()
    bad = {"settings": {"provider": "nope", "max_tokens": "many", "temperature": -1}}
    settings_path(root).write_text(json.dumps(bad), encoding="utf-8")
    loaded = _load(root)
    assert loaded.provider != "nope"
    assert isinstance(loaded.max_tokens, int)


def test_ui_state_round_trips_and_survives_settings_saves(root: Path) -> None:
    settings = _load(root)
    save_ui({"geometry": "abc", "rail": "chats"}, settings, root)
    save_settings(settings, root=root)
    assert load_ui(root) == {"geometry": "abc", "rail": "chats"}


def test_write_is_atomic(root: Path, monkeypatch) -> None:
    settings = _load(root)
    save_settings(settings, root=root)
    assert not settings_path(root).with_name("settings.json.tmp").exists()
    assert settings_store.read_store(root)["schema"] == SETTINGS_SCHEMA


@pytest.mark.parametrize("bad", [-1, 101, "50", True, 12.5])
def test_out_of_range_intensity_is_ignored(root: Path, bad) -> None:
    from agent_project.consts import GLASS_INTENSITY_DEFAULT
    from agent_project.settings_store import settings_path

    root.mkdir(exist_ok=True)
    settings_path(root).write_text(
        json.dumps({"settings": {"glass_intensity": bad}}), encoding="utf-8"
    )
    assert _load(root).glass_intensity == GLASS_INTENSITY_DEFAULT


def test_unknown_device_permission_is_ignored(root: Path) -> None:
    root.mkdir()
    (root / "settings.json").write_text('{"device_permission": "root"}')
    assert _load(root).device_permission == "ask"


def _write_schema(root: Path, schema: int, max_tokens: int) -> None:
    root.mkdir(exist_ok=True)
    payload = {"schema": schema, "settings": {"max_tokens": max_tokens}}
    settings_path(root).write_text(json.dumps(payload), encoding="utf-8")


def test_schema_one_default_token_limit_moves_to_the_new_default(tmp_path) -> None:
    _write_schema(tmp_path, 1, OLD_MODEL_MAX_TOKENS)
    assert _load(tmp_path).max_tokens == MODEL_MAX_TOKENS


def test_schema_one_explicit_token_limit_is_kept(tmp_path) -> None:
    _write_schema(tmp_path, 1, 2048)
    assert _load(tmp_path).max_tokens == 2048


def test_schema_two_keeps_a_deliberate_old_default(tmp_path) -> None:
    _write_schema(tmp_path, SETTINGS_SCHEMA, OLD_MODEL_MAX_TOKENS)
    assert _load(tmp_path).max_tokens == OLD_MODEL_MAX_TOKENS
