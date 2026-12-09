"""Glass status line, fake-library controller, opaque-QSS audit, slider wiring."""

from __future__ import annotations

import re
from types import SimpleNamespace

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QWidget

from agent_project.gui import glass
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.theme import (
    TOKENS,
    apply_glass_intensity,
    build_qss,
    native_alpha,
)

TRANSPARENT_NAMES = ("window-root", "transcript-host", "column")
OPAQUE_BACKGROUND = re.compile(r"background:\s*qlineargradient|background:\s*#")


class FakeGlassLibrary:
    """Stands in for pyqt-liquidglass: records what the controller asks for."""

    def __init__(self, applies: bool = True) -> None:
        self.prepared = 0
        self.applied: list[object] = []
        self._applies = applies
        self.GlassOptions = lambda corner_radius: SimpleNamespace(radius=corner_radius)

    def prepare_window_for_glass(self, window, full_size_content=False) -> None:
        self.prepared += 1

    def apply_glass_to_window(self, window, options):
        self.applied.append(window)
        return object() if self._applies else None

    def apply_glass_to_widget(self, widget, options):
        self.applied.append(widget)
        return object()


def _controller(monkeypatch, library, setting="auto") -> glass.GlassController:
    monkeypatch.setattr(glass, "_cocoa_allowed", lambda _setting: "")
    monkeypatch.setattr(glass, "_load_library", lambda: library)
    monkeypatch.setattr(glass.sys, "platform", "darwin")
    return glass.GlassController(setting)


def test_controller_prepares_and_activates_a_fake_library(qapp, monkeypatch) -> None:
    library = FakeGlassLibrary()
    controller = _controller(monkeypatch, library)
    window = QWidget()
    controller.prepare(window)
    assert library.prepared == 0
    assert not window.isVisible()
    assert window.testAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
    controller.activate(window, 16)
    assert library.prepared == 1
    assert controller.window_active
    assert controller.status().startswith("Glass: native")


def test_failed_attach_is_reported_not_hidden(qapp, monkeypatch) -> None:
    controller = _controller(monkeypatch, FakeGlassLibrary(applies=False))
    window = QWidget()
    controller.prepare(window)
    controller.activate(window, 16)
    assert not controller.window_active
    assert "could not attach" in controller.status()


def test_status_says_why_there_is_no_glass(qapp, monkeypatch) -> None:
    monkeypatch.setattr(
        glass, "_cocoa_allowed", lambda _s: glass.GLASS_STATUS_OFF_REDUCE
    )
    assert "Reduce transparency" in glass.GlassController("auto").status()
    monkeypatch.setattr(glass, "_cocoa_allowed", lambda _s: "")
    monkeypatch.setattr(glass, "_load_library", lambda: None)
    monkeypatch.setattr(glass, "pyobjc_available", lambda: False)
    status = glass.GlassController("auto").status()
    assert "pyqt-liquidglass not installed" in status


def test_settings_tab_shows_the_status_line(make_window) -> None:
    dialog = SettingsDialog(
        make_window()._chat.settings, glass_status="Glass: native (test)"
    )
    assert dialog.glass_status_label.text() == "Glass: native (test)"


def test_qss_never_paints_opaque_roots_while_glass_is_active() -> None:
    apply_glass_intensity(60)
    sheet = build_qss(TOKENS)
    blocks = re.findall(r"([^{}]+)\{([^{}]*)\}", sheet)
    for selector, body in blocks:
        if any(name in selector for name in TRANSPARENT_NAMES):
            assert "background: transparent" in body, selector
        if "QWidget#window-root" in selector:
            assert not OPAQUE_BACKGROUND.search(body)


def test_slider_pushes_native_alpha(make_window) -> None:
    seen: list[int] = []
    dialog = SettingsDialog(make_window()._chat.settings, on_intensity=seen.append)
    dialog._intensity.setValue(30)
    dialog._push_intensity()
    assert seen == [30]
    assert 0 < native_alpha(30) < native_alpha(100)


class _FakeView:
    def __init__(self, with_state: bool) -> None:
        self.states: list[int] = []
        if with_state:
            self.setState_ = self.states.append  # noqa: N815 - Cocoa naming

    def subviews(self) -> list:
        return []


class _Root:
    def __init__(self, views: list) -> None:
        self._views = views

    def subviews(self) -> list:
        return self._views


def _named(name: str, view: _FakeView) -> _FakeView:
    view.__class__ = type(name, (_FakeView,), {})
    return view


def test_keep_effects_active_counts_only_views_that_can_be_forced() -> None:
    plain = _named("NSVisualEffectView", _FakeView(with_state=True))
    glassy = _named("NSGlassEffectView", _FakeView(with_state=False))
    assert glass.keep_effects_active(_Root([plain, glassy])) == 1
    assert plain.states == [glass.NS_VISUAL_EFFECT_ACTIVE]
    assert glass.keep_effects_active(_Root([glassy])) == 0


def test_a_glass_class_without_state_defaults_to_vibrancy() -> None:
    class NSGlassEffectView:  # no setState_, as on macOS 26
        pass

    class WithState:
        def setState_(self, state) -> None:  # noqa: N802 - Cocoa naming
            pass

    assert glass.choose_glass_kind("", NSGlassEffectView) == "vibrancy"
    assert glass.choose_glass_kind("", WithState) == "glass"
    assert glass.choose_glass_kind("", None) == "glass"
    assert glass.choose_glass_kind("glass", NSGlassEffectView) == "glass"
    assert glass.choose_glass_kind("vibrancy", None) == "vibrancy"
