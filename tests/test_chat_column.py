"""The transcript fills the column; the top bar and composer float above it."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint  # noqa: E402

from agent_project.gui.theme import TOKENS  # noqa: E402

MESSAGES = 40


def _shown(make_window, qapp):
    window = make_window()
    window.resize(TOKENS.layout.window_width, TOKENS.layout.window_height)
    window.show()
    qapp.processEvents()
    return window


def _fill(window, qapp) -> None:
    for index in range(MESSAGES):
        window._log.add_user(f"message {index} " * 8)
    qapp.processEvents()
    window._column.relayout()
    qapp.processEvents()


def _y_in_column(window, widget) -> int:
    in_window = widget.mapTo(window, widget.rect().topLeft())
    return in_window.y() - window._column.y()


def test_transcript_viewport_fills_the_column(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    window._log.add_user("hello")
    qapp.processEvents()
    column = window._column
    log = window._log
    assert log.mapTo(column, log.rect().topLeft()).y() == 0
    assert log.height() == column.height()
    assert window._topbar.parent() is window
    assert window._composer.parent() is window
    assert window._composer.geometry().bottom() == column.y() + column.height() - 1


def test_last_message_rests_above_the_composer_when_pinned(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    _fill(window, qapp)
    log = window._log
    last = log._layout.itemAt(log._layout.count() - 2).widget()
    bottom = last.mapTo(window._column, last.rect().bottomLeft()).y()
    assert bottom < _y_in_column(window, window._composer)


def test_scrolled_up_message_sits_under_the_top_bar(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    _fill(window, qapp)
    bar = window._log.verticalScrollBar()
    bar.setValue(bar.maximum() // 2)
    qapp.processEvents()
    log = window._log
    tops = [
        _y_in_column(window, log._layout.itemAt(index).widget())
        for index in range(log._layout.count() - 1)
        if log._layout.itemAt(index).widget() is not None
    ]
    under_bar = [top for top in tops if top < window._topbar.height()]
    assert under_bar


def test_inset_follows_composer_growth(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    before = window._log._insets[1]
    window._prompt.setPlainText("\n".join(["line"] * 12))
    qapp.processEvents()
    assert window._log._insets[1] > before
    assert window._log._insets[1] == window._composer.height()


def test_pinned_transcript_stays_at_the_end_after_growth(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    _fill(window, qapp)
    bar = window._log.verticalScrollBar()
    assert bar.value() == bar.maximum()
    window._prompt.setPlainText("\n".join(["line"] * 12))
    qapp.processEvents()
    assert bar.value() == bar.maximum()


def test_empty_state_is_centred_between_the_overlays(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    top, bottom = window._log._insets
    margins = window._empty._layout.contentsMargins()
    assert (margins.top(), margins.bottom()) == (top, bottom)


def _viewport_point(window, x: int, y: int):
    """A column-coordinate point as the transcript viewport sees it."""
    viewport = window._log.viewport()
    return viewport.mapFrom(window._column, QPoint(x, y))


def test_glass_mode_masks_the_top_bar_and_composer_only(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    window._solid = False
    window._column.apply_masks()
    mask = window._log.viewport().mask()
    column = window._column
    top = window._topbar.height()
    composer = window._composer
    glass = composer.glass_rect().toRect().translated(composer.pos() - column.pos())
    assert not mask.contains(_viewport_point(window, column.width() // 2, top // 2))
    assert not mask.contains(_viewport_point(window, *glass.center().toTuple()))
    assert mask.contains(_viewport_point(window, column.width() // 2, top + 2))
    assert mask.contains(
        _viewport_point(window, column.width() // 2, top + TOKENS.layout.edge_fade // 2)
    )
    middle = (top + glass.top()) // 2
    assert mask.contains(_viewport_point(window, column.width() // 2, middle))


def test_solid_mode_has_no_mask(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    window._solid = False
    window._column.apply_masks()
    assert not window._log.viewport().mask().isEmpty()
    window._solid = True
    window._column.apply_masks()
    assert window._log.viewport().mask().isEmpty()
