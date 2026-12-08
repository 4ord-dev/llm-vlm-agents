"""Offscreen screenshots for prompt 7: composer, dock, Bluetooth, Settings.

Usage: uv run python scripts/p7_screens.py   (writes notes/screens-p7/*.png)
"""

import os
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ["AGENTIC_HOME"] = tempfile.mkdtemp()

from PySide6.QtCore import QThreadPool
from PySide6.QtWidgets import QApplication

from agent_project.bluetooth.backends.mock import MockBleBackend
from agent_project.bluetooth.models import ClassicDevice
from agent_project.bluetooth.service import BluetoothService
from agent_project.consts import SECTION_CHATS, SECTION_NONE
from agent_project.gui import motion
from agent_project.gui.app import AgenticWindow
from agent_project.gui.bluetooth_panel import BluetoothPanel
from agent_project.gui.settings_dialog import SettingsDialog
from agent_project.gui.theme import GLASS_QSS

OUT = Path(__file__).resolve().parent.parent / "notes" / "screens-p7"
SETTLE_PASSES = 6
LONG_PASTE_LINES = 60


def settle(app: QApplication) -> None:
    for _ in range(SETTLE_PASSES):
        QThreadPool.globalInstance().waitForDone()
        app.processEvents()


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    app = QApplication([])
    app.setStyleSheet(GLASS_QSS)
    window = AgenticWindow()
    motion.set_enabled(False)
    window.resize(1180, 800)
    window.show()
    settle(app)
    window._log.add_user("Show me a long answer")
    window._log.add_agent("Sure.\n\n- one\n- two\n\n" + "A long reply. " * 30)
    settle(app)
    window._rail.select_section(SECTION_CHATS)
    settle(app)
    window.grab().save(str(OUT / "dock-open.png"))
    window._rail.select_section(SECTION_NONE)
    settle(app)
    window.grab().save(str(OUT / "dock-closed.png"))
    window._prompt.setPlainText("\n".join(["pasted line"] * LONG_PASTE_LINES))
    settle(app)
    window.grab().save(str(OUT / "composer-long-paste.png"))
    window._prompt.setPlainText("")
    window._prompt.setPlainText("Hello")
    settle(app)
    window.grab().save(str(OUT / "composer-short.png"))

    classic = [
        ClassicDevice("WH-1000XM4", "Headset", True, "0x054c", "0x0d58"),
        ClassicDevice("LE_WH-1000XM4", "", True, "0x054c", "0x0d58"),
        ClassicDevice("BSK V3 PRO", "Mouse", False),
    ]
    service = BluetoothService(
        MockBleBackend(), Path(tempfile.mkdtemp()) / "bt.json", lambda: classic
    )
    panel = BluetoothPanel(lambda: service, lambda: True, lambda _v: None)
    panel.resize(380, 640)
    panel.show()
    settle(app)
    panel.scan()
    settle(app)
    panel.entries[0].row.click()
    settle(app)
    settle(app)
    panel.grab().save(str(OUT / "bluetooth.png"))

    dialog = SettingsDialog(window._chat.settings)
    dialog.show()
    settle(app)
    dialog.grab().save(str(OUT / "settings.png"))
    dialog.close()
    window.close()


if __name__ == "__main__":
    main()
