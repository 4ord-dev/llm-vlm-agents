"""A video attached in a new chat stays on the user row after save and restart."""

from __future__ import annotations

import base64
import io
import stat
import sys
from pathlib import Path

from PySide6.QtWidgets import QLabel

from agent_project.chat_controller import ChatController
from agent_project.consts import ENV_FFMPEG, GUI_PLAY_MARK, POSTER_SUFFIX
from agent_project.files.tree import FileTree
from agent_project.gui.attach_bar import AttachStrip, AttachTile
from agent_project.session import load_chat
from agent_project.video_tool import write_poster

VIDEO_BYTES = b"\x00\x00\x00\x18ftypmp42"


def _tiles(window) -> list[AttachTile]:
    strips = [
        strip
        for strip in window._log.findChildren(AttachStrip)
        if strip.objectName() == "attach-strip"
    ]
    assert len(strips) == 1
    return strips[0].findChildren(AttachTile)


def _saved_videos(window) -> list[str]:
    loaded = load_chat(window._chat.session["id"], window._chat.chats_root)
    assert loaded is not None
    turns = loaded.get("turns") or []
    assert turns
    return [item["virtual"] for item in turns[-1].get("attachments") or []]


def test_a_new_chat_keeps_a_video_on_the_user_row(
    make_window, tmp_path: Path, monkeypatch
) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(VIDEO_BYTES)

    def hold(self, goal: str, images: list[str] | None = None):
        del goal, images
        self._busy = True
        return None

    monkeypatch.setattr(ChatController, "start", hold)
    window = make_window()
    try:
        window._new_chat()
        window._attach_path(video)
        window._prompt.setText("")
        window._send()
        assert len(_tiles(window)) == 1
        assert _saved_videos(window)
        window._chat._busy = False
        fresh = make_window()
        try:
            fresh._open_chat(window._chat.session["id"])
            assert len(_tiles(fresh)) == 1
        finally:
            fresh.close()
            fresh.deleteLater()
    finally:
        window._chat._busy = False


def test_a_video_with_text_stays_on_the_user_row(
    make_window, tmp_path: Path, monkeypatch
) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(VIDEO_BYTES)

    def hold(self, goal: str, images: list[str] | None = None):
        del goal, images
        self._busy = True
        return None

    monkeypatch.setattr(ChatController, "start", hold)
    window = make_window()
    try:
        window._new_chat()
        window._attach_path(video)
        window._prompt.setText("look at this")
        window._send()
        assert len(_tiles(window)) == 1
        saved = _saved_videos(window)
        assert saved
        assert Path(saved[0]).suffix == ".mp4"
        labels = [label.text() for label in _tiles(window)[0].findChildren(QLabel)]
        assert labels
    finally:
        window._chat._busy = False


def _jpeg() -> bytes:
    from PIL import Image

    buffer = io.BytesIO()
    Image.new("RGB", (4, 4), (20, 40, 60)).save(buffer, format="JPEG")
    return buffer.getvalue()


def _install_ffmpeg(tmp_path: Path, monkeypatch, jpeg: bytes) -> None:
    binary = tmp_path / "bin" / "ffmpeg"
    binary.parent.mkdir()
    encoded = base64.b64encode(jpeg).decode("ascii")
    binary.write_text(
        "\n".join(
            [
                "#!" + sys.executable,
                "import base64",
                "import sys",
                "from pathlib import Path",
                f"Path(sys.argv[-1]).write_bytes(base64.b64decode({encoded!r}))",
            ]
        ),
        encoding="utf-8",
    )
    binary.chmod(binary.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv(ENV_FFMPEG, str(binary))


def test_a_fake_ffmpeg_writes_a_poster_the_tree_hides(
    store, tmp_path: Path, monkeypatch
) -> None:
    host = store.resolve("/data")[1]
    video = host / "clip.mp4"
    video.write_bytes(VIDEO_BYTES)
    _install_ffmpeg(tmp_path, monkeypatch, _jpeg())
    poster = write_poster(video)
    assert poster is not None
    assert poster.name == f"clip{POSTER_SUFFIX}"
    tree = FileTree(store)
    tree.list_children("/data")
    names = {entry.name for entry in tree.loaded("/data")}
    assert "clip.mp4" in names
    assert poster.name not in names


def test_a_missing_ffmpeg_keeps_the_extension_and_the_play_mark(
    qapp, tmp_path: Path, monkeypatch
) -> None:
    monkeypatch.setenv(ENV_FFMPEG, str(tmp_path / "missing-ffmpeg"))
    video = tmp_path / "clip.mp4"
    video.write_bytes(VIDEO_BYTES)
    assert write_poster(video) is None
    tile = AttachTile("/data/attachments/clip.mp4", video, removable=False)
    try:
        texts = [label.text() for label in tile.findChildren(QLabel)]
        assert "MP4" in texts
        assert GUI_PLAY_MARK in texts
    finally:
        tile.deleteLater()


def test_an_existing_poster_is_the_tile_face(qapp, tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(VIDEO_BYTES)
    video.with_name(f"clip{POSTER_SUFFIX}").write_bytes(_jpeg())
    tile = AttachTile("/data/attachments/clip.mp4", video, removable=True)
    try:
        preview = tile.findChild(QLabel, "attach-ext")
        assert preview is not None
        assert not preview.pixmap().isNull()
        play = tile.findChild(QLabel, "play-glyph")
        assert play is not None and not play.isHidden()
    finally:
        tile.deleteLater()
