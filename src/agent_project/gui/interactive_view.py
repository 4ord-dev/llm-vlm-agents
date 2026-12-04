"""Full-width GUI host for the shared interactive engine."""

from __future__ import annotations

import asyncio
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QFont, QKeyEvent, QMouseEvent
from PySide6.QtWidgets import (
    QFrame,
    QLabel,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)
from textual.app import App, ComposeResult

from agent_project.consts import (
    GUI_CHAT_AGENT_TITLE,
    GUI_INTERACTIVE_CELL_HEIGHT,
    GUI_INTERACTIVE_CELL_WIDTH,
    GUI_INTERACTIVE_COLS,
    GUI_INTERACTIVE_ROWS,
    GUI_INTERACTIVE_TICK,
    HIDE_CODE_LABEL,
    INTERACTIVE_REFRESH_LABEL,
    SHOW_CODE_LABEL,
)
from agent_project.interactive import InteractiveView
from agent_project.interactive_input import detect_input_methods


class _SurfaceApp(App[None]):
    CSS = """
    Screen { background: #12151c; overflow: auto; }
    InteractiveView { width: 1fr; height: auto; margin: 0; }
    """

    def __init__(self, title: str, code: str) -> None:
        super().__init__()
        self._title = title
        self._code = code

    def compose(self) -> ComposeResult:
        yield InteractiveView(self._title, self._code)


class InteractiveMessage(QFrame):
    """Agent-side message that fills the chat width and hosts a live widget."""

    def __init__(self, title: str, code: str) -> None:
        super().__init__()
        self.setObjectName("interactive-message")
        self._title = title.strip() or "Interactive"
        self._code = code
        self._code_shown = False
        profile = detect_input_methods()
        methods = ", ".join(str(item) for item in profile["methods"])
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(8)
        heading = QLabel(GUI_CHAT_AGENT_TITLE)
        heading.setObjectName("bubble-title")
        title_label = QLabel(self._title)
        hint = QLabel(
            f"Inputs: {methods}. Preferred pointer: {profile['preferred_pointer']}."
        )
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        self._surface = _LiveSurface(self._title, self._code)
        self._code_view = QPlainTextEdit(self._code)
        self._code_view.setReadOnly(True)
        self._code_view.hide()
        show = QPushButton(SHOW_CODE_LABEL)
        show.setObjectName("show-code")
        show.clicked.connect(self._toggle_code)
        self._show = show
        layout.addWidget(heading)
        layout.addWidget(title_label)
        layout.addWidget(hint)
        layout.addWidget(self._surface, 1)
        layout.addWidget(show, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._code_view)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._menu)

    def _toggle_code(self) -> None:
        self._code_shown = not self._code_shown
        self._code_view.setVisible(self._code_shown)
        self._show.setText(HIDE_CODE_LABEL if self._code_shown else SHOW_CODE_LABEL)

    def _menu(self, pos) -> None:
        menu = QMenu(self)
        menu.addAction(INTERACTIVE_REFRESH_LABEL, self._surface.reload)
        menu.exec(self.mapToGlobal(pos))

    def shutdown(self) -> None:
        self._surface.shutdown()


class _LiveSurface(QWidget):
    _frame = Signal(str)

    def __init__(self, title: str, code: str) -> None:
        super().__init__()
        self._title = title
        self._code = code
        self._stop = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pilot = None
        self._thread: threading.Thread | None = None
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        self._view = QPlainTextEdit()
        self._view.setReadOnly(True)
        self._view.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._view.setFont(QFont("Menlo", 12))
        self._view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = QVBoxLayout(self)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(self._view)
        self._frame.connect(self._show_frame)
        self._boot()

    def reload(self) -> None:
        self.shutdown()
        self._stop = threading.Event()
        self._boot()

    def shutdown(self) -> None:
        self._stop.set()
        loop = self._loop
        if loop is not None:
            loop.call_soon_threadsafe(loop.stop)
        thread = self._thread
        if thread is not None:
            thread.join(timeout=1)
        self._thread = None
        self._pilot = None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        cell = self._cell(event.position().x(), event.position().y())
        button = 1
        if event.button() == Qt.MouseButton.RightButton:
            return super().mousePressEvent(event)
        if event.button() == Qt.MouseButton.MiddleButton:
            button = 2
        self._call(self._click(cell[0], cell[1], button))
        super().mousePressEvent(event)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.text() or _qt_key_name(event)
        if key:
            self._call(self._press(key))
        super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:
        delta = event.angleDelta().y()
        name = "up" if delta > 0 else "down"
        self._call(self._press(name))
        event.accept()

    def _boot(self) -> None:
        title = self._title
        code = self._code
        stop = self._stop

        def runner() -> None:
            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)
            loop.run_until_complete(self._run_app(title, code, stop))

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()

    async def _run_app(self, title: str, code: str, stop: threading.Event) -> None:
        app = _SurfaceApp(title, code)
        async with app.run_test(
            size=(GUI_INTERACTIVE_COLS, GUI_INTERACTIVE_ROWS)
        ) as pilot:
            self._pilot = pilot
            while not stop.is_set():
                self._frame.emit(app.export_screenshot())
                await asyncio.sleep(GUI_INTERACTIVE_TICK)

    async def _click(self, x: int, y: int, button: int) -> None:
        if self._pilot is None:
            return
        await self._pilot.click(offset=(x, y), button=button)

    async def _press(self, key: str) -> None:
        if self._pilot is None:
            return
        await self._pilot.press(key)

    def _call(self, coro) -> None:
        loop = self._loop
        if loop is None:
            return
        asyncio.run_coroutine_threadsafe(coro, loop)

    def _show_frame(self, text: str) -> None:
        self._view.setPlainText(text)
        lines = max(text.count("\n") + 1, 1)
        height = lines * GUI_INTERACTIVE_CELL_HEIGHT
        self._view.setFixedHeight(height)

    def _cell(self, x: float, y: float) -> tuple[int, int]:
        col = max(0, int(x // GUI_INTERACTIVE_CELL_WIDTH))
        row = max(0, int(y // GUI_INTERACTIVE_CELL_HEIGHT))
        return col, row


def _qt_key_name(event: QKeyEvent) -> str:
    mapping = {
        Qt.Key.Key_Return: "enter",
        Qt.Key.Key_Enter: "enter",
        Qt.Key.Key_Escape: "escape",
        Qt.Key.Key_Backspace: "backspace",
        Qt.Key.Key_Tab: "tab",
        Qt.Key.Key_Up: "up",
        Qt.Key.Key_Down: "down",
        Qt.Key.Key_Left: "left",
        Qt.Key.Key_Right: "right",
        Qt.Key.Key_Space: "space",
    }
    return mapping.get(event.key(), "")
