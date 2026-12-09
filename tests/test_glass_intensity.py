"""The glass intensity slider: monotonic colours, live window, native views."""

import os
import re
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from agent_project.consts import GLASS_INTENSITY_DEFAULT  # noqa: E402
from agent_project.gui.glass import effect_views  # noqa: E402
from agent_project.gui.settings_dialog import SettingsDialog  # noqa: E402
from agent_project.gui.theme import (  # noqa: E402
    TOKENS,
    Tokens,
    apply_glass_intensity,
    build_qss,
    native_alpha,
    qss_color,
)

_LEVELS = (0, 50, 100)


def _fill_alpha(intensity: int) -> int:
    apply_glass_intensity(intensity)
    return TOKENS.glass_fill[3]


def test_fill_alpha_falls_as_the_glass_gets_clearer() -> None:
    alphas = [_fill_alpha(level) for level in _LEVELS]
    assert alphas[0] == 255
    assert alphas == sorted(alphas, reverse=True)
    assert len(set(alphas)) == len(alphas)


def test_strong_fill_and_stroke_follow_the_slider() -> None:
    apply_glass_intensity(0)
    solid_strong, solid_stroke = TOKENS.glass_fill_strong[3], TOKENS.glass_stroke[3]
    apply_glass_intensity(100)
    assert TOKENS.glass_fill_strong[3] < solid_strong
    assert TOKENS.glass_stroke[3] < solid_stroke


def test_qss_carries_the_current_colours() -> None:
    for level in _LEVELS:
        apply_glass_intensity(level)
        alpha = TOKENS.glass_fill[3]
        assert re.search(rf"rgba\(\d+, \d+, \d+, {alpha}\)", build_qss(TOKENS))


def test_native_alpha_is_monotonic() -> None:
    values = [native_alpha(level) for level in _LEVELS]
    assert values == sorted(values)
    assert values[-1] == 1.0


def test_hundred_is_the_original_look() -> None:
    from agent_project.gui.theme import Tokens

    apply_glass_intensity(100)
    base = Tokens()
    assert TOKENS.glass_fill == base.glass_fill
    assert TOKENS.glass_stroke == base.glass_stroke


def test_live_window_recolours_without_new_widgets(make_window) -> None:
    window = make_window()
    panels = window._panels()
    window._apply_glass_intensity(0)
    assert TOKENS.glass_fill[3] == 255
    assert window._solid_look
    window._apply_glass_intensity(80)
    assert not window._solid_look
    assert window._panels() == panels


def test_slider_updates_the_window_after_the_debounce(make_window) -> None:
    window = make_window()
    seen: list[int] = []
    dialog = SettingsDialog(window._chat.settings, on_intensity=seen.append)
    dialog._intensity.setValue(35)
    dialog._intensity.setValue(36)
    deadline = time.monotonic() + 1.0
    while not seen and time.monotonic() < deadline:
        QApplication.processEvents()
    assert seen == [36]


def test_saving_reads_slider_and_motion_toggle(make_window) -> None:
    window = make_window()
    dialog = SettingsDialog(window._chat.settings)
    dialog._intensity.setValue(42)
    dialog._reduce_motion.setChecked(True)
    dialog._read_fields()
    saved = dialog.saved_settings()
    assert (saved.glass_intensity, saved.reduce_motion) == (42, True)


class _FakeView:
    def __init__(self, name: str, children=()) -> None:
        self.__class__ = type(name, (_FakeView,), {})
        self._children = list(children)

    def subviews(self):
        return self._children


@pytest.mark.parametrize("name", ["NSVisualEffectView", "NSGlassEffectView"])
def test_effect_views_are_found_at_any_depth(name: str) -> None:
    inner = _FakeView(name)
    root = _FakeView("NSView", [_FakeView("NSView", [inner]), _FakeView("NSView")])
    assert effect_views(root) == [inner]


def test_bubbles_and_panels_are_denser_than_the_plain_glass_fill() -> None:
    tokens = Tokens()
    apply_glass_intensity(GLASS_INTENSITY_DEFAULT, tokens)
    assert tokens.bubble_fill[3] > tokens.glass_fill[3]
    assert tokens.panel_fill[3] > tokens.glass_fill[3]
    assert tokens.bubble_fill[3] <= 255 and tokens.panel_fill[3] <= 255
    qss = build_qss(tokens)
    assert qss_color(tokens.bubble_fill) in qss


def test_at_zero_intensity_bubbles_and_panels_are_solid() -> None:
    tokens = Tokens()
    apply_glass_intensity(0, tokens)
    assert tokens.bubble_fill[3] == tokens.panel_fill[3] == 255
    assert tokens.bubble_fill == tokens.glass_fill_solid
