"""Sliding the side panel moves and stretches the chat column together, every frame."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from agent_project.gui.theme import TOKENS

_FRAMES = 30
_SETTLE = 6
_GAP = TOKENS.spacing.md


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


def test_column_x_and_width_change_together_without_a_snap_at_the_end(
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
    assert opening_widths == sorted(opening_widths, reverse=True)
    assert window._column.x() + opening_widths[-1] == window.width() - _GAP
    closing_xs, closing_widths = _slide(window, False)
    assert closing_xs == sorted(closing_xs, reverse=True)
    assert closing_widths == sorted(closing_widths)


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
