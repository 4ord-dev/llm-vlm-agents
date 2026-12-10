"""Window drag from empty chrome and zoom on double-click."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QEvent, QPointF, Qt  # noqa: E402
from PySide6.QtGui import QMouseEvent, QPointingDevice  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project.gui import drag_region  # noqa: E402


def _mouse(kind: QEvent.Type, point: QPointF) -> QMouseEvent:
    return QMouseEvent(
        kind,
        point,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPointingDevice.primaryPointingDevice(),
    )


def _empty_spot(window) -> QPointF:
    bar = window._topbar
    return QPointF(5, bar.height() / 2)


def test_press_on_empty_topbar_starts_system_move(make_window, monkeypatch) -> None:
    window = make_window()
    window.show()
    QApplication.processEvents()
    moves: list[int] = []
    monkeypatch.setattr(
        type(window.windowHandle()), "startSystemMove", lambda self: moves.append(1)
    )
    event = _mouse(QEvent.Type.MouseButtonPress, _empty_spot(window))
    QApplication.sendEvent(window._topbar, event)
    assert moves == [1]


def test_press_on_model_pill_does_not_move(make_window, monkeypatch) -> None:
    window = make_window()
    window.show()
    QApplication.processEvents()
    moves: list[int] = []
    monkeypatch.setattr(
        type(window.windowHandle()), "startSystemMove", lambda self: moves.append(1)
    )
    pill = window._topbar.model_pill
    centre = window._topbar.mapFromGlobal(pill.mapToGlobal(pill.rect().center()))
    event = _mouse(QEvent.Type.MouseButtonPress, QPointF(centre))
    QApplication.sendEvent(window._topbar, event)
    assert moves == []


def test_double_click_toggles_zoom(make_window, monkeypatch) -> None:
    window = make_window()
    window.show()
    monkeypatch.setattr(drag_region, "double_click_action", lambda: "Maximize")
    zooms: list[str] = []
    monkeypatch.setattr(window, "showMaximized", lambda: zooms.append("max"))
    monkeypatch.setattr(window, "showNormal", lambda: zooms.append("normal"))
    event = _mouse(QEvent.Type.MouseButtonDblClick, _empty_spot(window))
    QApplication.sendEvent(window._topbar, event)
    assert zooms == ["max"]


def test_double_click_none_does_nothing(make_window, monkeypatch) -> None:
    window = make_window()
    monkeypatch.setattr(drag_region, "double_click_action", lambda: "None")
    zooms: list[str] = []
    monkeypatch.setattr(window, "showMaximized", lambda: zooms.append("max"))
    window._drag.zoom()
    assert zooms == []


def test_topbar_is_the_titlebar_row(make_window, monkeypatch) -> None:
    from agent_project.gui import app as gui_app
    from agent_project.gui.theme import TOKENS

    monkeypatch.setattr(gui_app, "safe_top_margin", lambda _window: 52)
    window = make_window()
    window.show()
    QApplication.processEvents()
    bar = window._topbar
    assert bar.height() == max(52, TOKENS.layout.titlebar_min)
    assert bar.mapTo(window, bar.rect().topLeft()).y() == 0
    assert window._rail.y() == TOKENS.spacing.md


def test_rail_and_dock_have_equal_top_and_bottom_gaps(make_window, monkeypatch) -> None:
    from agent_project.gui import app as gui_app
    from agent_project.gui.theme import TOKENS

    safe = 52
    monkeypatch.setattr(gui_app, "safe_top_margin", lambda _window: safe)
    window = make_window()
    window.show()
    QApplication.processEvents()
    gap = TOKENS.spacing.md
    rail = window._rail
    assert rail.y() == gap
    assert window.height() - (rail.y() + rail.height()) == gap
    clip = window._dock.parentWidget()
    assert clip.y() == gap
    assert window.height() - (clip.y() + clip.height()) == gap
    new_chat = rail._new
    top = new_chat.mapTo(window, new_chat.rect().topLeft()).y()
    assert top >= safe
