"""Sliding the side panel moves the chat column every frame, resizes it rarely."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

_FRAMES = 30
_MAX_RESIZES = 2
_SETTLE = 6


def _settle() -> None:
    for _ in range(_SETTLE):
        QApplication.processEvents()


def _slide(window, opening: bool) -> tuple[list[int], list[int]]:
    shell = window._shell
    column = window._column
    xs: list[int] = []
    widths: list[int] = []
    shell.set_open(opening)
    for frame in range(_FRAMES + 1):
        value = frame / _FRAMES
        shell._set_reveal(value if opening else 1.0 - value)
        xs.append(column.x())
        widths.append(column.width())
    shell._finish()
    return xs, widths


def test_column_x_is_monotonic_each_frame_and_resizes_at_most_twice(
    make_window,
) -> None:
    window = make_window()
    window.resize(1200, 800)
    window.show()
    _settle()
    window._shell.set_open(False)
    _settle()
    opening_xs, opening_widths = _slide(window, True)
    assert opening_xs == sorted(opening_xs)
    assert len(set(opening_xs)) > _FRAMES // 2
    assert len(set(opening_widths)) <= _MAX_RESIZES
    closing_xs, closing_widths = _slide(window, False)
    assert closing_xs == sorted(closing_xs, reverse=True)
    assert len(set(closing_widths)) <= _MAX_RESIZES


def test_column_ends_where_a_full_layout_puts_it(make_window) -> None:
    window = make_window()
    window.resize(1200, 800)
    window.show()
    _settle()
    shell = window._shell
    _slide(window, False)
    closed = window._column.geometry()
    shell.relayout()
    assert window._column.geometry() == closed
    _slide(window, True)
    opened = window._column.geometry()
    shell.relayout()
    assert window._column.geometry() == opened


def test_the_column_reaches_the_window_bottom_with_the_dock_open_and_closed(
    make_window,
) -> None:
    window = make_window()
    window.resize(1200, 800)
    window.show()
    _settle()
    for opening in (True, False):
        _slide(window, opening)
        assert window._column.geometry().bottom() == window.height() - 1
