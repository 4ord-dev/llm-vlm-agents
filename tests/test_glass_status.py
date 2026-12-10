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


def _cocoa_controller(monkeypatch) -> tuple[glass.GlassController, list[int]]:
    """A controller that thinks it runs on Cocoa with Liquid Glass available."""

    class NSGlassEffectView:  # no setState_, as on macOS 26
        pass

    created: list[int] = []
    controller = glass.GlassController("auto")
    monkeypatch.setattr(glass.QGuiApplication, "platformName", lambda: "cocoa")
    monkeypatch.setattr(glass, "pyobjc_available", lambda: True)
    monkeypatch.setattr(glass, "_appkit_glass_class", lambda: NSGlassEffectView)
    monkeypatch.setattr(
        controller, "_apply_fallback", lambda _window: created.append(1) or True
    )
    monkeypatch.setattr(controller, "_keep_active", lambda _window: None)
    monkeypatch.setattr(controller, "_no_open_animation", lambda _window: None)
    return controller, created


def test_early_activation_builds_the_glass_once_and_later_calls_do_nothing(
    qapp, monkeypatch
) -> None:
    controller, created = _cocoa_controller(monkeypatch)
    window = QWidget()
    assert controller.activate_early(window) is True
    assert controller.window_active
    assert controller.activate(window, 10.0) is False
    assert controller.activate(window, 10.0) is False
    assert created == [1]
    window.deleteLater()


def test_a_second_activation_without_early_glass_is_ignored(qapp, monkeypatch) -> None:
    controller, created = _cocoa_controller(monkeypatch)
    window = QWidget()
    assert controller.activate(window, 10.0) is True
    assert controller.activate(window, 10.0) is False
    assert created == [1]
    window.deleteLater()


def _fake_native(active: bool, key: bool, calls: list[str]) -> tuple:
    native = SimpleNamespace(
        isKeyWindow=lambda: key,
        makeKeyAndOrderFront_=lambda _sender: calls.append("order"),
    )
    view = SimpleNamespace(window=lambda: native)
    objc = SimpleNamespace(objc_object=lambda c_void_p: view)
    app = SimpleNamespace(
        isActive=lambda: active,
        activateIgnoringOtherApps_=lambda _flag: calls.append("activate"),
    )
    return objc, SimpleNamespace(NSApp=app)


def _make_key_calls(monkeypatch, active: bool, key: bool) -> list[str]:
    calls: list[str] = []
    objc, appkit = _fake_native(active, key, calls)
    modules = {"objc": objc, "AppKit": appkit}
    monkeypatch.setattr(glass.QGuiApplication, "platformName", lambda: "cocoa")
    monkeypatch.setattr(glass.importlib, "import_module", modules.__getitem__)
    window = SimpleNamespace(winId=lambda: 1)
    glass.GlassController.make_key(window)
    return calls


def test_make_key_skips_both_calls_when_already_active_and_key(monkeypatch) -> None:
    assert _make_key_calls(monkeypatch, active=True, key=True) == []


def test_make_key_asks_when_the_window_is_not_key(monkeypatch) -> None:
    assert _make_key_calls(monkeypatch, active=True, key=False) == [
        "activate",
        "order",
    ]


def test_the_ledger_is_silent_without_the_debug_switch(monkeypatch, capsys) -> None:
    from agent_project.consts import GUI_DEBUG_PAINT_ENV
    from agent_project.gui import paint_debug

    monkeypatch.delenv(GUI_DEBUG_PAINT_ENV, raising=False)
    paint_debug.log("glass: something")
    assert capsys.readouterr().err == ""
    monkeypatch.setenv(GUI_DEBUG_PAINT_ENV, "1")
    paint_debug.log("glass: something")
    assert "glass: something" in capsys.readouterr().err


def test_showing_twice_never_prepares_the_window_again(make_window, qapp) -> None:
    library = FakeGlassLibrary()
    window = make_window()
    window._glass._library = library
    window.show()
    qapp.processEvents()
    window.hide()
    window.show()
    qapp.processEvents()
    assert library.prepared == 1


class _FakeCenter:
    def __init__(self) -> None:
        self.handlers: dict[str, object] = {}

    def addObserverForName_object_queue_usingBlock_(  # noqa: N802 - Cocoa naming
        self, name, source, queue, handler
    ):
        self.handlers[name] = handler
        return name


def _ledger(monkeypatch, capsys):
    from agent_project.consts import GUI_DEBUG_PAINT_ENV
    from agent_project.gui import paint_debug

    monkeypatch.setenv(GUI_DEBUG_PAINT_ENV, "1")
    center = _FakeCenter()
    native = SimpleNamespace(
        occlusionState=lambda: 8194,
        isKeyWindow=lambda: True,
        isMiniaturized=lambda: False,
    )
    sampled: list[tuple] = []
    monkeypatch.setattr(
        paint_debug,
        "log_native_timeline",
        lambda window, reason="show", span_ms=0: sampled.append((reason, span_ms)),
    )
    window = QWidget()
    ledger = paint_debug.install_native_ledger(window, center=center, native=native)
    return ledger, center, sampled, window


def test_the_native_ledger_observes_exactly_the_named_notifications(
    monkeypatch, capsys
) -> None:
    from agent_project.consts import (
        GUI_NATIVE_RESTORE_SPAN_MS,
        NATIVE_APP_NOTIFICATIONS,
        NATIVE_WINDOW_NOTIFICATIONS,
    )

    ledger, center, sampled, window = _ledger(monkeypatch, capsys)
    assert ledger is not None
    assert set(center.handlers) == {
        *NATIVE_WINDOW_NOTIFICATIONS,
        *NATIVE_APP_NOTIFICATIONS,
    }
    capsys.readouterr()
    for name, handler in center.handlers.items():
        handler(None)
        assert capsys.readouterr().err.count(name) == 1
    handler = center.handlers["NSWindowDidDeminiaturizeNotification"]
    handler(None)
    assert sampled.count(("restore", GUI_NATIVE_RESTORE_SPAN_MS)) == 2
    window.deleteLater()


def test_the_native_ledger_is_off_without_the_switch_or_cocoa(
    monkeypatch, qapp
) -> None:
    from agent_project.consts import GUI_DEBUG_PAINT_ENV
    from agent_project.gui import paint_debug

    window = QWidget()
    monkeypatch.delenv(GUI_DEBUG_PAINT_ENV, raising=False)
    assert paint_debug.install_native_ledger(window, center=_FakeCenter()) is None
    monkeypatch.setenv(GUI_DEBUG_PAINT_ENV, "1")
    assert paint_debug.install_native_ledger(window) is None
    window.deleteLater()


def test_a_log_line_can_name_its_caller(monkeypatch, capsys) -> None:
    from agent_project.consts import GUI_DEBUG_PAINT_ENV
    from agent_project.gui import paint_debug

    monkeypatch.setenv(GUI_DEBUG_PAINT_ENV, "1")
    paint_debug.log("hello", caller=True)
    assert "<- test_glass_status.py:" in capsys.readouterr().err


def test_the_snapshot_survives_a_view_without_a_layer(monkeypatch) -> None:
    from agent_project.gui import paint_debug

    class Bare:
        def alphaValue(self) -> float:  # noqa: N802
            return 1.0

        def material(self) -> int:
            return 21

        def blendingMode(self) -> int:  # noqa: N802
            return 0

    text = paint_debug._describe_view(Bare())
    assert "material=21" in text and "blending=0" in text
