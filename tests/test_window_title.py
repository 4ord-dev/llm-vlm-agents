"""The native window title is hidden once, on the first show."""

from __future__ import annotations

from agent_project.gui import app as app_module


def test_the_first_show_hides_the_native_title_once(make_window, monkeypatch) -> None:
    calls: list[object] = []
    monkeypatch.setattr(app_module, "hide_window_title", calls.append)
    window = make_window()
    window.show()
    window.hide()
    window.show()
    assert calls == [window]
