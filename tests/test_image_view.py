"""Images open fitted in the viewer, zoom, and hide the mode button."""

from __future__ import annotations

from pathlib import Path

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QImage, QWheelEvent
from PySide6.QtWidgets import QApplication, QLabel

from agent_project.consts import SECTION_FILES
from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.viewer import ViewerState
from agent_project.gui.image_view import ImageView
from agent_project.gui.zoom_consts import IMAGE_BROKEN_MESSAGE

DATA_ROOT = "/data"
PICTURE = "wide.png"
BROKEN = "broken.png"
PICTURE_WIDTH = 400
PICTURE_HEIGHT = 100
ZOOM_IN = 2.0
WHEEL_STEP = 120
WHEEL_STEPS = 6
PHONE = "dev-1"
REMOTE_PICTURE = "/device/dev-1/home/shot.png"


def _png_bytes(tmp_path: Path) -> bytes:
    image = QImage(PICTURE_WIDTH, PICTURE_HEIGHT, QImage.Format.Format_RGB32)
    image.fill(QColor("red"))
    target = tmp_path / "made.png"
    assert image.save(str(target))
    return target.read_bytes()


@pytest.fixture
def window(make_window, tmp_path: Path, still_motion):
    window = make_window()
    _virtual, host = window._chat.store.resolve(DATA_ROOT)
    (Path(host) / PICTURE).write_bytes(_png_bytes(tmp_path))
    (Path(host) / BROKEN).write_bytes(b"\x89PNG\r\n\x1a\nnot a picture")
    window.resize(900, 700)
    window.show()
    window._rail.select_section(SECTION_FILES)
    QApplication.processEvents()
    return window


def _open(window, name: str) -> None:
    window._open_file(f"{DATA_ROOT}/{name}")
    QApplication.processEvents()


def test_a_png_opens_fitted_and_hides_the_mode_button(window) -> None:
    _open(window, PICTURE)
    view = window._viewer_page.zoom_view()
    assert isinstance(view, ImageView)
    assert view.is_fitted()
    expected = min(view.width() / PICTURE_WIDTH, view.height() / PICTURE_HEIGHT)
    assert view.scale() == pytest.approx(expected)
    assert not window._topbar.mode_pill.isVisible()
    assert not window._topbar.lock_button.isVisible()
    assert window._actions_panel.fit_button.isVisible()
    assert not window._actions_panel.line_numbers_button.isVisible()


def test_zoom_changes_the_scale_and_fit_resets_it(window) -> None:
    _open(window, PICTURE)
    view = window._viewer_page.zoom_view()
    fitted = view.scale()
    view.zoom_by(ZOOM_IN)
    assert not view.is_fitted()
    assert view.scale() == pytest.approx(fitted * ZOOM_IN)
    assert view.badge_text()
    window._actions_panel.actual_button.click()
    assert view.scale() == pytest.approx(1.0)
    window._actions_panel.fit_button.click()
    assert view.is_fitted()
    assert view.scale() == pytest.approx(fitted)


def test_cmd_scroll_zooms_and_a_zoomed_picture_pans(window) -> None:
    _open(window, PICTURE)
    view = window._viewer_page.zoom_view()
    fitted = view.scale()
    assert not view.can_pan()
    centre = QPointF(view.width() / 2, view.height() / 2)
    event = QWheelEvent(
        centre,
        view.mapToGlobal(centre),
        QPoint(),
        QPoint(0, WHEEL_STEP * WHEEL_STEPS),
        Qt.MouseButton.NoButton,
        Qt.KeyboardModifier.ControlModifier,
        Qt.ScrollPhase.NoScrollPhase,
        False,
    )
    QApplication.sendEvent(view, event)
    assert view.scale() > fitted
    assert view.can_pan()


def test_a_broken_image_says_so(window) -> None:
    _open(window, BROKEN)
    assert window._viewer_page.zoom_view() is None
    texts = [label.text() for label in window._viewer_page.body().findChildren(QLabel)]
    assert IMAGE_BROKEN_MESSAGE in texts


def test_a_remote_image_is_shown(window, tmp_path: Path, monkeypatch) -> None:
    backend = MockBackend()
    hub = DeviceHub(backend, tmp_path / "devices.json")
    hub.backend = backend
    try:
        hub.discover(1)
        hub.pair(PHONE, MOCK_CODE)
        hub.connect(PHONE)
        backend.files["/home/shot.png"] = _png_bytes(tmp_path)
        monkeypatch.setattr("agent_project.gui.app.device_hub", lambda: hub)
        window._viewer = ViewerState(
            window._chat.store, hub, window._viewer.trust, window._viewer.modes
        )
        window._open_file(REMOTE_PICTURE)
        QApplication.processEvents()
        view = window._viewer_page.zoom_view()
        assert isinstance(view, ImageView)
    finally:
        hub.close()
