"""Image and SVG kinds, and the mode remembered for each kind."""

from __future__ import annotations

from pathlib import Path

from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import IMAGE_MAX_BYTES, MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.viewer import (
    FILE_IMAGE,
    FILE_MARKDOWN,
    FILE_SVG,
    FILE_TEXT,
    FILE_TOO_LARGE,
    MODE_EDITING,
    MODE_READING,
    MODE_SPLIT,
    MODE_VIEW,
    MODE_VISUAL,
    PNG_MAGIC,
    ModeMemory,
    ViewerState,
    default_mode,
    load_modes,
    modes_for,
)
from agent_project.mounts import Store
from agent_project.settings import load_settings

PHONE = "dev-1"
ONE_BYTE = 1
JPEG_BYTES = b"\xff\xd8\xff\xe0"
GIF_BYTES = b"GIF89a"
WEBP_BYTES = b"RIFF\x00\x00\x00\x00WEBP"
BMP_BYTES = b"BM\x00\x00"
TIFF_BYTES = b"II*\x00"
SVG_SOURCE = "<svg><g></g></svg>\n"
SVG_XML = '<?xml version="1.0"?>\n<svg></svg>\n'
SVG_BROKEN = "<svg><g>\n"


def test_the_mode_table_matches_the_kind() -> None:
    assert modes_for(FILE_MARKDOWN) == (MODE_READING, MODE_EDITING, MODE_SPLIT)
    assert modes_for(FILE_SVG) == (MODE_VISUAL, MODE_EDITING, MODE_SPLIT)
    assert modes_for(FILE_TEXT) == (MODE_READING, MODE_EDITING)
    assert modes_for(FILE_IMAGE) == ()
    assert default_mode(FILE_SVG) == MODE_VISUAL
    assert default_mode(FILE_IMAGE) == MODE_VIEW
    assert default_mode(FILE_TEXT) == MODE_READING


def test_suffix_and_magic_bytes_pick_the_kind(store: Store, tmp_path: Path) -> None:
    host = tmp_path / "data"
    (host / "shot.png").write_bytes(b"\x89PNG\r\n")
    (host / "photo.jpg").write_bytes(JPEG_BYTES)
    (host / "anim.gif").write_bytes(GIF_BYTES)
    (host / "still.webp").write_bytes(WEBP_BYTES)
    (host / "scan.bmp").write_bytes(BMP_BYTES)
    (host / "scan.tiff").write_bytes(TIFF_BYTES)
    (host / "hidden.txt").write_bytes(PNG_MAGIC + b"px")
    (host / "icon.svg").write_text(SVG_BROKEN, encoding="utf-8")
    (host / "poster.txt").write_text(SVG_XML, encoding="utf-8")
    (host / "note.md").write_text("# Hi\n", encoding="utf-8")
    (host / "plain.txt").write_text("hello\n", encoding="utf-8")
    viewer = ViewerState(store)
    assert viewer.open("/data/shot.png").kind == FILE_IMAGE
    assert viewer.open("/data/photo.jpg").kind == FILE_IMAGE
    assert viewer.open("/data/anim.gif").kind == FILE_IMAGE
    assert viewer.open("/data/still.webp").kind == FILE_IMAGE
    assert viewer.open("/data/scan.bmp").kind == FILE_IMAGE
    assert viewer.open("/data/scan.tiff").kind == FILE_IMAGE
    hidden = viewer.open("/data/hidden.txt")
    assert hidden.kind == FILE_IMAGE
    assert viewer.data.startswith(PNG_MAGIC)
    assert viewer.text == ""
    broken = viewer.open("/data/icon.svg")
    assert broken.kind == FILE_SVG
    assert broken.mode == MODE_VISUAL
    assert viewer.text == SVG_BROKEN
    assert viewer.open("/data/poster.txt").kind == FILE_SVG
    assert viewer.open("/data/note.md").kind == FILE_MARKDOWN
    assert viewer.open("/data/plain.txt").kind == FILE_TEXT


def test_an_image_over_the_cap_is_too_large(store: Store, tmp_path: Path) -> None:
    host = tmp_path / "data"
    huge = host / "huge.png"
    huge.write_bytes(PNG_MAGIC)
    with huge.open("ab") as handle:
        handle.truncate(IMAGE_MAX_BYTES + ONE_BYTE)
    opened = ViewerState(store).open("/data/huge.png")
    assert opened.kind == FILE_TOO_LARGE
    assert opened.size == IMAGE_MAX_BYTES + ONE_BYTE


def test_saved_mode_is_per_kind_and_untrusted_editing_falls_back(
    store: Store, tmp_path: Path
) -> None:
    host = tmp_path / "data"
    (host / "note.md").write_text("# Hi\n", encoding="utf-8")
    (host / "icon.svg").write_text(SVG_SOURCE, encoding="utf-8")
    (host / "plain.txt").write_text("hello\n", encoding="utf-8")
    memory = ModeMemory()
    memory.remember(FILE_MARKDOWN, MODE_SPLIT)
    memory.remember(FILE_SVG, MODE_EDITING)
    memory.remember(FILE_TEXT, MODE_EDITING)
    memory.remember(FILE_IMAGE, MODE_EDITING)
    settings = load_settings(project_root=tmp_path)
    memory.save(settings, tmp_path)
    loaded = load_modes(tmp_path)
    assert loaded.choose(FILE_MARKDOWN, True) == MODE_SPLIT
    assert loaded.choose(FILE_MARKDOWN, False) == MODE_READING
    assert loaded.choose(FILE_SVG, False) == MODE_VISUAL
    assert loaded.choose(FILE_TEXT, False) == MODE_READING
    assert loaded.choose(FILE_IMAGE, True) == MODE_VIEW
    viewer = ViewerState(store, modes=loaded)
    assert viewer.open("/data/note.md").mode == MODE_READING
    viewer.trust.trust_file("/data/note.md")
    assert viewer.open("/data/note.md").mode == MODE_SPLIT
    assert viewer.open("/data/icon.svg").mode == MODE_VISUAL
    viewer.trust.trust_file("/data/plain.txt")
    opened = viewer.open("/data/plain.txt")
    assert opened.mode == MODE_EDITING
    viewer.set_mode(MODE_READING)
    assert loaded.choose(FILE_TEXT, True) == MODE_READING


def test_a_remote_image_comes_back_as_bytes(store: Store, tmp_path: Path) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        backend.files["/home/shot.png"] = PNG_MAGIC + b"px"
        viewer = ViewerState(store, hub)
        opened = viewer.open("/device/dev-1/home/shot.png")
        assert opened.kind == FILE_IMAGE
        assert opened.mode == MODE_VIEW
        assert viewer.data == PNG_MAGIC + b"px"
        assert viewer.text == ""
    finally:
        hub.close()
