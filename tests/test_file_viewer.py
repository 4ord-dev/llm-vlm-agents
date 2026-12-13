"""Opening a file for the viewer, and the trust list that survives a reload."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.viewer import (
    FILE_BINARY,
    FILE_ERROR,
    FILE_IMAGE,
    FILE_MARKDOWN,
    FILE_TEXT,
    FILE_TOO_LARGE,
    MODE_EDITING,
    MODE_READING,
    MODE_VIEW,
    VIEWER_MAX_BYTES,
    TrustStore,
    ViewerState,
    load_trust,
)
from agent_project.mounts import Store, StorePathError
from agent_project.settings import load_settings

PHONE = "dev-1"
HOME_NOTE = "/device/dev-1/home/note.txt"
ONE_BYTE = 1


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


def test_open_local_markdown_then_switch_and_close(
    store: Store, tmp_path: Path
) -> None:
    host = tmp_path / "data"
    (host / "note.md").write_text("# Title\n", encoding="utf-8")
    (host / "plain.txt").write_text("hello\n", encoding="utf-8")
    viewer = ViewerState(store)
    opened = viewer.open("/data/note.md")
    assert opened.kind == FILE_MARKDOWN
    assert opened.mode == MODE_READING
    assert opened.name == "note.md"
    assert opened.real.endswith("note.md")
    assert viewer.text == "# Title\n"
    switched = viewer.open("/data/plain.txt")
    assert switched.kind == FILE_TEXT
    assert switched.virtual == "/data/plain.txt"
    assert viewer.text == "hello\n"
    viewer.close()
    assert viewer.open_file is None
    assert viewer.text == ""


def test_binary_and_too_large_are_not_returned_as_text(
    store: Store, tmp_path: Path
) -> None:
    host = tmp_path / "data"
    (host / "pic.png").write_bytes(b"\x89PNG\r\n")
    (host / "pack.zip").write_bytes(b"PK\x03\x04")
    (host / "bad.txt").write_bytes(b"hello\x00there")
    (host / "huge.txt").write_bytes(b"x" * (VIEWER_MAX_BYTES + ONE_BYTE))
    viewer = ViewerState(store)
    image = viewer.open("/data/pic.png")
    assert image.kind == FILE_IMAGE
    assert image.mode == MODE_VIEW
    assert viewer.text == ""
    binary = viewer.open("/data/pack.zip")
    assert binary.kind == FILE_BINARY
    assert viewer.text == ""
    nul = viewer.open("/data/bad.txt")
    assert nul.kind == FILE_BINARY
    assert viewer.text == ""
    huge = viewer.open("/data/huge.txt")
    assert huge.kind == FILE_TOO_LARGE
    assert huge.size == VIEWER_MAX_BYTES + ONE_BYTE
    assert viewer.text == ""


def test_denied_file_is_not_read(store: Store, tmp_path: Path) -> None:
    (tmp_path / "data" / ".env").write_text("SECRET=1\n", encoding="utf-8")
    viewer = ViewerState(store)
    with pytest.raises(StorePathError):
        viewer.open("/data/.env")
    assert viewer.open_file is None
    assert viewer.text == ""


def test_remote_text_and_offline_device(store: Store, hub: DeviceHub) -> None:
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    viewer = ViewerState(store, hub)
    opened = viewer.open(HOME_NOTE)
    assert opened.kind == FILE_TEXT
    assert opened.device_id == PHONE
    assert opened.real == "dev-1:/home/note.txt"
    assert viewer.text == "hello from the phone"
    sent = [item for item in hub.backend.delivered if item[1] == "read_file"]
    assert sent[-1][2]["path"] == "/home/note.txt"
    hub.disconnect(PHONE)
    before = len(hub.backend.delivered)
    offline = viewer.open(HOME_NOTE)
    assert offline.kind == FILE_ERROR
    assert viewer.text == ""
    assert len(hub.backend.delivered) == before


def test_trust_is_by_path_component_and_survives_reload(tmp_path: Path) -> None:
    settings = load_settings(project_root=tmp_path)
    trust = TrustStore()
    trust.trust_path("/data-storage/books")
    trust.trust_file("/data/only.md")
    assert trust.is_trusted("/data-storage/books/a/b.md")
    assert not trust.is_trusted("/data-storage/books2/x.md")
    assert trust.is_trusted("/data/only.md")
    assert not trust.is_trusted("/data/other.md")
    trust.save(settings, tmp_path)
    loaded = load_trust(tmp_path)
    assert loaded.is_trusted("/data-storage/books/a/b.md")
    assert not loaded.is_trusted("/data-storage/books2/x.md")
    assert loaded.is_trusted("/data/only.md")


def test_editing_waits_until_the_file_is_trusted(store: Store, tmp_path: Path) -> None:
    (tmp_path / "data" / "note.md").write_text("# Title\n", encoding="utf-8")
    viewer = ViewerState(store)
    viewer.open("/data/note.md")
    viewer.set_mode(MODE_EDITING)
    assert viewer.open_file is not None
    assert viewer.open_file.mode == MODE_READING
    viewer.trust.trust_file("/data/note.md")
    viewer.set_mode(MODE_EDITING)
    assert viewer.open_file.mode == MODE_EDITING
