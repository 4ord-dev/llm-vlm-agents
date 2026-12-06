"""Chips open folders in the file manager and files in a preview."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QPushButton  # noqa: E402

from agent_project.gui import open_actions  # noqa: E402
from agent_project.gui.attach_bar import AttachStrip  # noqa: E402
from agent_project.gui.chat_view import ChatTranscript  # noqa: E402
from agent_project.gui.citations import CitationBar, PreviewDialog  # noqa: E402
from agent_project.gui.toast import Toast  # noqa: E402
from agent_project.open_targets import OpenTargetError, resolve_for_open  # noqa: E402


@pytest.fixture
def qapp():
    return QApplication.instance() or QApplication([])


def test_citation_tooltip_comes_from_resolver(qapp):
    bar = CitationBar(["/data/inbox.md"], [], lambda v: f"host of {v}")
    button = bar.findChild(QPushButton)
    assert button.toolTip() == "host of /data/inbox.md"


def test_transcript_passes_tooltip_resolver(qapp):
    view = ChatTranscript()
    view.tooltip_for = lambda virtual: "tip:" + virtual
    view.add_agent("see", cited=["/data/inbox.md"])
    buttons = [b for b in view.findChildren(QPushButton) if b.objectName() == "cite"]
    assert buttons[0].toolTip() == "tip:/data/inbox.md"


def test_sent_attachment_chip_opens(qapp):
    strip = AttachStrip(removable=False)
    strip.set_items([("/data/screen.png", None)])
    seen: list[str] = []
    strip.opened.connect(seen.append)
    tile = strip.findChildren(type(strip.layout().itemAt(0).widget()))[0]
    QTest.mouseClick(tile, Qt.MouseButton.LeftButton)
    assert seen == ["/data/screen.png"]


def test_preview_has_open_and_reveal(qapp, tmp_path, monkeypatch):
    calls: list[tuple[str, object]] = []
    monkeypatch.setattr(open_actions, "open_host", lambda h: calls.append(("open", h)))
    monkeypatch.setattr(
        open_actions, "reveal_host", lambda h: calls.append(("reveal", h))
    )
    file = tmp_path / "a.txt"
    file.write_text("hello")
    dialog = PreviewDialog("/data/a.txt", file)
    buttons = {b.text(): b for b in dialog.findChildren(QPushButton)}
    buttons["Open"].click()
    buttons["Reveal in Finder"].click()
    assert calls == [("open", file), ("reveal", file)]


def test_reveal_falls_back_to_parent_folder(qapp, tmp_path, monkeypatch):
    opened: list[object] = []
    monkeypatch.setattr(open_actions, "reveal_command", lambda _h: None)
    monkeypatch.setattr(open_actions, "open_host", opened.append)
    open_actions.reveal_host(tmp_path / "x.txt")
    assert opened == [tmp_path]


def test_missing_path_is_an_inline_toast(qapp, store):
    from PySide6.QtWidgets import QWidget

    parent = QWidget()
    parent.resize(400, 300)
    parent.show()
    toast = Toast(parent)
    with pytest.raises(OpenTargetError) as raised:
        resolve_for_open(store, "/data/missing.txt")
    toast.show_message(str(raised.value))
    assert toast.isVisible()
    assert toast.text() == "/data/missing.txt is not in the store."
