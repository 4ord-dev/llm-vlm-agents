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
        point,
        Qt.MouseButton.LeftButton,
        Qt.MouseButton.LeftButton,
        Qt.KeyboardModifier.NoModifier,
        QPointingDevice.primaryPointingDevice(),
    )


def _empty_spot(window) -> QPointF:
    bar = window._topbar
    return QPointF(5, bar.height() / 2)


def _drag_setup(make_window, monkeypatch):
    window = make_window()
    window.show()
    QApplication.processEvents()
    moves: list[int] = []
    monkeypatch.setattr(
        type(window.windowHandle()), "startSystemMove", lambda self: moves.append(1)
    )
    return window, moves


def _press_and_move(window, distance: float) -> None:
    start = _empty_spot(window)
    QApplication.sendEvent(window._topbar, _mouse(QEvent.Type.MouseButtonPress, start))
    QApplication.sendEvent(
        window._topbar,
        _mouse(QEvent.Type.MouseMove, QPointF(start.x() + distance, start.y())),
    )


def test_press_alone_does_not_start_a_move(make_window, monkeypatch) -> None:
    window, moves = _drag_setup(make_window, monkeypatch)
    event = _mouse(QEvent.Type.MouseButtonPress, _empty_spot(window))
    QApplication.sendEvent(window._topbar, event)
    assert moves == []


def test_drag_past_the_distance_starts_one_system_move(
    make_window, monkeypatch
) -> None:
    window, moves = _drag_setup(make_window, monkeypatch)
    far = QApplication.startDragDistance() * 3
    _press_and_move(window, far)
    again = _mouse(QEvent.Type.MouseMove, QPointF(_empty_spot(window).x() + far * 2, 5))
    QApplication.sendEvent(window._topbar, again)
    assert moves == [1]


def test_a_tiny_move_does_not_start_a_system_move(make_window, monkeypatch) -> None:
    window, moves = _drag_setup(make_window, monkeypatch)
    _press_and_move(window, 1)
    assert moves == []


def test_release_forgets_the_press(make_window, monkeypatch) -> None:
    window, moves = _drag_setup(make_window, monkeypatch)
    start = _empty_spot(window)
    QApplication.sendEvent(window._topbar, _mouse(QEvent.Type.MouseButtonPress, start))
    QApplication.sendEvent(
        window._topbar, _mouse(QEvent.Type.MouseButtonRelease, start)
    )
    far = QApplication.startDragDistance() * 3
    QApplication.sendEvent(
        window._topbar,
        _mouse(QEvent.Type.MouseMove, QPointF(start.x() + far, start.y())),
    )
    assert moves == []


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
    assert window._rail.y() == 52


def test_the_rail_keeps_its_top_and_the_side_panel_rises(
    make_window, monkeypatch
) -> None:
    from agent_project.gui import app as gui_app
    from agent_project.gui.theme import TOKENS

    safe = 52
    monkeypatch.setattr(gui_app, "safe_top_margin", lambda _window: safe)
    window = make_window()
    window.show()
    QApplication.processEvents()
    gap = TOKENS.spacing.md
    rail = window._rail
    assert rail.y() == safe
    assert window.height() - (rail.y() + rail.height()) == gap
    clip = window._dock.parentWidget()
    assert clip.y() == gap
    assert window.height() - (clip.y() + clip.height()) == gap
    new_chat = rail._new
    assert new_chat.mapTo(window, new_chat.rect().topLeft()).y() >= safe
