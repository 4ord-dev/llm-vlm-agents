"""The transcript fills the column; the top bar and composer float above it."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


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


def test_the_viewport_has_no_mask_in_glass_or_solid_mode(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    for solid in (False, True):
        window._solid = solid
        window._apply_translucency()
        assert window._log.viewport().mask().isEmpty()


SLIDE_STEPS = (0.0, 0.25, 0.5, 0.75, 1.0)
RELAYOUT_WAIT_MS = 80
FRAME_BUDGET_MS = 10.0


def _slide_frame(window, qapp, value: float) -> None:
    window._shell._set_reveal(value)
    qapp.sendPostedEvents(None, 0)
    qapp.processEvents()


def _widest_bubble(window) -> int:
    from agent_project.gui.chat_view import ChatBubble

    return max(b.width() for b in window.findChildren(ChatBubble))


def test_the_column_stretches_live_while_the_panel_slides(make_window, qapp) -> None:
    from PySide6.QtTest import QTest

    window = _shown(make_window, qapp)
    _fill(window, qapp)
    widths, bubbles = [], []
    for value in reversed(SLIDE_STEPS):
        _slide_frame(window, qapp, value)
        QTest.qWait(RELAYOUT_WAIT_MS)
        widths.append(window._column.width())
        bubbles.append(_widest_bubble(window))
        assert window._column.x() + window._column.width() == window.width() - (
            TOKENS.spacing.md
        )
    assert widths == sorted(widths)
    assert bubbles == sorted(bubbles)
    assert bubbles[-1] <= widths[-1]
    before = window._column.geometry()
    window._shell._finish()
    assert window._column.geometry() == before


def test_a_slide_frame_is_cheap_with_forty_bubbles(make_window, qapp) -> None:
    import statistics
    import time

    window = _shown(make_window, qapp)
    _fill(window, qapp)
    costs = []
    for value in (*reversed(SLIDE_STEPS), *SLIDE_STEPS):
        started = time.perf_counter()
        _slide_frame(window, qapp, value)
        costs.append((time.perf_counter() - started) * 1000)
    assert statistics.median(costs) <= FRAME_BUDGET_MS, costs


def test_grabbing_after_a_repeated_show_works(make_window, qapp) -> None:
    window = _shown(make_window, qapp)
    window._fade.set_active(True)
    window.hide()
    window.show()
    qapp.processEvents()
    assert not window.grab().isNull()


SLIDE_WAIT_MS = 300
MAX_SLIDE_BUILDS = 2


def test_a_real_slide_ends_where_a_relayout_puts_everything(make_window, qapp) -> None:
    from PySide6.QtTest import QTest

    from agent_project.gui import backdrop, motion

    window = _shown(make_window, qapp)
    _fill(window, qapp)
    motion.set_enabled(True)
    try:
        builds = backdrop.builds()
        window._shell.set_open(False)
        QTest.qWait(SLIDE_WAIT_MS)
        assert backdrop.builds() - builds <= MAX_SLIDE_BUILDS
    finally:
        motion.set_enabled(False)
    column = window._column.geometry()
    composer = window._composer.geometry()
    window._shell.relayout()
    window._column.relayout()
    assert window._column.geometry() == column
    assert window._composer.geometry() == composer
