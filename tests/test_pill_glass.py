"""The label pill, Share and the mode button are as dark as the input field."""

from __future__ import annotations

from PySide6.QtWidgets import QApplication

from agent_project.gui import glass_pill
from agent_project.gui.theme import TOKENS

_RED_WEIGHT = 0.299
_GREEN_WEIGHT = 0.587
_BLUE_WEIGHT = 0.114
_FULL = 255


def _luminance(tint: tuple[int, int, int, int]) -> float:
    """Brightness of the tint laid over white glass: darker means lower."""
    red, green, blue, alpha = tint
    covered = alpha / _FULL
    mixed = [
        channel * covered + _FULL * (1 - covered) for channel in (red, green, blue)
    ]
    return _RED_WEIGHT * mixed[0] + _GREEN_WEIGHT * mixed[1] + _BLUE_WEIGHT * mixed[2]


def test_the_pill_tint_is_at_least_as_dark_as_the_input_glass() -> None:
    glass = TOKENS.glass
    assert _luminance(glass.pill_tint) <= _luminance(glass.composer_tint)
    assert glass.pill_tint[3] >= glass.composer_tint[3]


def test_the_pills_paint_with_the_pill_tint(make_window, monkeypatch) -> None:
    window = make_window()
    seen: list[object] = []
    original = glass_pill.paint_glass

    def spy(painter, rect, radius, blurred, stroke, tint=None, *rest):
        seen.append(tint)
        return original(painter, rect, radius, blurred, stroke, tint, *rest)

    monkeypatch.setattr(glass_pill, "paint_glass", spy)
    window.show()
    topbar = window._topbar
    topbar.mode_pill.show()
    QApplication.processEvents()
    for pill in (topbar.model_pill, topbar.mode_pill, topbar.share_pill):
        pill.grab()
    assert seen
    assert set(seen) == {TOKENS.glass.pill_tint}
