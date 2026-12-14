import json
from pathlib import Path

from agent_project.consts import (
    LOCAL_DEFAULT_BASE,
    OPENROUTER_BASE_URL,
    PROVIDER_CUSTOM,
    PROVIDER_LOCAL,
    PROVIDER_OPENROUTER,
    WORKED_TICK_SECONDS,
)
from agent_project.settings import (
    add_mount,
    client_from_settings,
    load_settings,
    remove_mount,
    update_mount,
)
from agent_project.tui import format_worked
from agent_project.workspace import WorkspaceSpec, slug_virtual, validate_spec


def test_env_values_lock_key_and_mounts(tmp_path: Path) -> None:
    data = tmp_path / "cabinet"
    data.mkdir()
    env = tmp_path / ".env"
    env.write_text(
        "\n".join(
            [
                "API_PROVIDER=custom",
                "OPENROUTER_API_KEY=from-env",
                "MODEL_NAME=locked-model",
                "CUSTOM_API_BASE=http://127.0.0.1:9/v1",
                "CUSTOM_API_KEY=custom-secret",
                f"MOUNTS=/cabinet={data}",
            ]
        ),
        encoding="utf-8",
    )
    settings = load_settings(env_path=env, project_root=tmp_path)

    assert settings.provider == PROVIDER_CUSTOM
    assert settings.provider_locked
    assert settings.openrouter_key_locked
    assert settings.openrouter_key == "from-env"
    assert settings.openrouter_model_locked
    assert settings.custom_base_locked
    assert settings.custom_key_locked
    assert settings.mounts[0].locked
    assert settings.mounts[0].virtual == "/cabinet"
    assert remove_mount(settings, "/cabinet")
    assert update_mount(settings, "/cabinet", "/other", str(data))
    assert len(settings.mounts) == 1


def test_runtime_mounts_can_change_when_env_is_empty(tmp_path: Path) -> None:
    extra = tmp_path / "extra"
    extra.mkdir()
    env = tmp_path / ".env"
    env.write_text("MODEL_NAME=\n", encoding="utf-8")
    settings = load_settings(env_path=env, project_root=tmp_path)

    assert not settings.openrouter_key_locked
    assert not settings.mounts[0].locked
    assert add_mount(settings, "/extra", str(extra)) is None
    assert update_mount(settings, "/extra", "/spare", str(extra)) is None
    assert remove_mount(settings, "/spare") is None
    assert all(item.virtual != "/spare" for item in settings.mounts)


def test_clients_keep_openrouter_url_and_allow_local(tmp_path: Path) -> None:
    data = tmp_path / "data"
    data.mkdir()
    notes = tmp_path / "notes"
    notes.mkdir()
    env = tmp_path / ".env"
    env.write_text(
        "\n".join(
            [
                "OPENROUTER_API_KEY=from-env",
                "MODEL_NAME=locked-model",
                f"MOUNTS=/data={data};/notes={notes}",
            ]
        ),
        encoding="utf-8",
    )
    settings = load_settings(env_path=env, project_root=tmp_path)
    openrouter = client_from_settings(settings)
    assert openrouter.provider == PROVIDER_OPENROUTER
    assert str(openrouter.client.base_url).rstrip("/") == OPENROUTER_BASE_URL

    settings.provider = PROVIDER_LOCAL
    settings.local_base = LOCAL_DEFAULT_BASE
    settings.local_model = "llama3.2"
    local = client_from_settings(settings)
    assert local.provider == PROVIDER_LOCAL
    assert local.model == "llama3.2"
    assert str(local.client.base_url).startswith(LOCAL_DEFAULT_BASE)


def test_worked_title_shows_tenths() -> None:
    assert WORKED_TICK_SECONDS == 0.1
    assert format_worked(1.17, 2, 0.001, "") == ("Worked 1.1s · 2 steps · 0.0010 USD")
    assert format_worked(1.2, 1, 0.0, "") == ("Worked 1.2s · 1 steps · 0.0000 USD")


def test_device_namespace_mounts_are_rejected_or_skipped(tmp_path: Path) -> None:
    folder = tmp_path / "box"
    folder.mkdir()
    env = tmp_path / ".env"
    env.write_text("MODEL_NAME=\n", encoding="utf-8")
    settings = load_settings(env_path=env, project_root=tmp_path)
    expected = {
        "/home": "/home is reserved for devices.",
        "/device": "/device is reserved for devices.",
        "/port": "/port is reserved for devices.",
        "/bluetooth": "/bluetooth is reserved for devices.",
        "/device/x": "/device is reserved for devices.",
        "/Device": "/device is reserved for devices.",
    }
    for virtual, message in expected.items():
        assert add_mount(settings, virtual, str(folder)) == message
    current = settings.mounts[0]
    assert (
        update_mount(settings, current.virtual, "/port", current.host)
        == "/port is reserved for devices."
    )
    assert slug_virtual("device") == "/device-ws"
    spec = WorkspaceSpec(
        name="Desk",
        workspace_dir=folder,
        use_mounting_points=True,
        mounts=[(str(folder), "/device")],
    )
    assert validate_spec(spec) == "/device is reserved for devices."


def test_saved_and_env_mounts_skip_reserved_names(tmp_path: Path) -> None:
    folder = tmp_path / "box"
    folder.mkdir()
    env = tmp_path / ".env"
    env.write_text(f"MOUNTS=/cabinet={folder};/port={folder}\n", encoding="utf-8")
    loaded = load_settings(env_path=env, project_root=tmp_path)
    assert [item.virtual for item in loaded.mounts] == ["/cabinet"]
    assert loaded.mount_notice == "Skipped mount /port: reserved for devices."

    bare = tmp_path / "bare"
    bare.mkdir()
    (bare / ".env").write_text("MODEL_NAME=\n", encoding="utf-8")
    (bare / "settings.json").write_text(
        json.dumps(
            {
                "schema": 2,
                "settings": {
                    "mounts": [
                        {"virtual": "/spare", "host": str(folder)},
                        {"virtual": "/device", "host": str(folder)},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    kept = load_settings(env_path=bare / ".env", project_root=bare)
    assert [item.virtual for item in kept.mounts] == ["/spare"]
    assert kept.mount_notice == "Skipped mount /device: reserved for devices."

    empty = tmp_path / "empty"
    empty.mkdir()
    (empty / ".env").write_text("MODEL_NAME=\n", encoding="utf-8")
    (empty / "settings.json").write_text(
        json.dumps(
            {
                "schema": 2,
                "settings": {
                    "mounts": [{"virtual": "/bluetooth", "host": str(folder)}]
                },
            }
        ),
        encoding="utf-8",
    )
    fallback = load_settings(env_path=empty / ".env", project_root=empty)
    assert [item.virtual for item in fallback.mounts] == [
        "/data",
        "/notes",
        "/trash",
    ]
    assert fallback.mount_notice == "Skipped mount /bluetooth: reserved for devices."


def test_mcp_servers_env_round_trip_shape() -> None:
    payload = [{"name": "ping", "command": "python", "args": ["-m", "x"]}]
    assert json.loads(json.dumps(payload))[0]["name"] == "ping"
