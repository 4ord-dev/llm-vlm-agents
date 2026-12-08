"""Re-showing the window never relays out twice and never paints nothing."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

_SETTLE = 6
_MAX_RELAYOUTS = 1


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def test_minimise_and_restore_relays_out_at_most_once(make_window) -> None:
    window = make_window()
    window.show()
    _settle()
    calls: list[int] = []
    original = window._column.relayout
    window._column.relayout = lambda: (calls.append(1), original())  # type: ignore[method-assign]
    window.showMinimized()
    _settle()
    window.showNormal()
    _settle()
    assert len(calls) <= _MAX_RELAYOUTS


def test_paint_over_native_glass_is_never_empty(make_window) -> None:
    window = make_window()
    window.show()
    _settle()
    window._glass.window_active = True
    window._solid_look = False
    image = window.grab().toImage()
    corner = image.pixelColor(0, 0)
    assert corner.alpha() > 0
    assert corner.alpha() < 255
