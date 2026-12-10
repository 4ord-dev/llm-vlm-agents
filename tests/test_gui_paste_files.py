"""Pasting a copied Finder file attaches the file, not its icon."""

import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QMimeData, QUrl  # noqa: E402
from PySide6.QtGui import QColor, QImage  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project.gui.composer import Composer  # noqa: E402

_ICON_SIDE_PX = 16


def _icon() -> QImage:
    image = QImage(_ICON_SIDE_PX, _ICON_SIDE_PX, QImage.Format.Format_ARGB32)
    image.fill(QColor("red"))
    return image


def _record(composer: Composer) -> tuple[list, list]:
    files: list = []
    images: list = []
    composer.files_pasted.connect(files.append)
    composer.image_pasted.connect(images.append)
    return files, images


def test_a_file_url_with_its_icon_pastes_as_a_file(qapp, tmp_path: Path) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(video))])
    mime.setImageData(_icon())
    composer = Composer()
    files, images = _record(composer)
    assert composer.canInsertFromMimeData(mime)
    composer.insertFromMimeData(mime)
    assert files == [[video]]
    assert images == []
    composer.deleteLater()


def test_an_image_alone_still_pastes_as_an_image(qapp) -> None:
    mime = QMimeData()
    mime.setImageData(_icon())
    composer = Composer()
    files, images = _record(composer)
    composer.insertFromMimeData(mime)
    assert files == []
    assert len(images) == 1
    composer.deleteLater()


def test_the_paste_action_attaches_the_clipboard_file_with_its_suffix(
    make_window, tmp_path: Path
) -> None:
    video = tmp_path / "clip.mp4"
    video.write_bytes(b"x")
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(video))])
    mime.setImageData(_icon())
    QApplication.clipboard().setMimeData(mime)
    window = make_window()
    try:
        window._paste_clipboard_image()
        assert [Path(item).suffix for item in window._pending] == [".mp4"]
    finally:
        QApplication.clipboard().clear()
