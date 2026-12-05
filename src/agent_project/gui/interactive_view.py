"""Full-width GUI host for the shared interactive engine."""

from __future__ import annotations

import asyncio
import threading

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeyEvent, QMouseEvent, QWheelEvent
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
    GUI_FAILED_MAX_CHARS,
    GUI_FAILED_PREFIX,
    GUI_INTERACTIVE_COLS,
    GUI_INTERACTIVE_JOIN_S,
    GUI_INTERACTIVE_ROWS,
    GUI_INTERACTIVE_TICK,
    HIDE_CODE_LABEL,
    INTERACTIVE_REFRESH_LABEL,
    SHOW_CODE_LABEL,
)
from agent_project.gui.terminal_canvas import Frame, TerminalCanvas, frame_strips
from agent_project.interactive import InteractiveView
from agent_project.interactive_input import detect_input_methods


class _SurfaceApp(App[None]):
    CSS = """
    Screen { background: #12151c; overflow: auto; }
    InteractiveView { width: 1fr; height: auto; margin: 0; }
    .show-code, .interactive-code, .interactive-title, .interactive-hint {
        display: none;
    }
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
        self.surface = _LiveSurface(self._title, self._code)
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
        layout.addWidget(self.surface, 0, Qt.AlignmentFlag.AlignLeft)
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
        menu.addAction(INTERACTIVE_REFRESH_LABEL, self.surface.reload)
        menu.exec(self.mapToGlobal(pos))

    def shutdown(self) -> None:
        self.surface.shutdown()


class _LiveSurface(QWidget):
    """Runs the Textual app on a worker thread and paints its screen natively."""

    _frame = Signal(object)
    _failed = Signal(str)

    def __init__(self, title: str, code: str) -> None:
        super().__init__()
        self._title = title
        self._code = code
        self._stop = threading.Event()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._pilot = None
        self._thread: threading.Thread | None = None
        self._scrollable = False
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.canvas = TerminalCanvas()
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        inner = QVBoxLayout(self)
        inner.setContentsMargins(0, 0, 0, 0)
        inner.addWidget(self.canvas)
        self._frame.connect(self.canvas.set_frame)
        self._failed.connect(self._show_failure)
        self._boot()

    @property
    def thread(self) -> threading.Thread | None:
        return self._thread

    def reload(self) -> None:
        self.shutdown()
        self.canvas.set_message("")
        self._stop = threading.Event()
        self._boot()

    def shutdown(self) -> None:
        """Ask the app to finish, then wait for its thread."""
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=GUI_INTERACTIVE_JOIN_S)
        self._pilot = None

    def mousePressEvent(self, event: QMouseEvent) -> None:
        self.setFocus(Qt.FocusReason.MouseFocusReason)
        if event.button() == Qt.MouseButton.RightButton:
            return super().mousePressEvent(event)
        button = 2 if event.button() == Qt.MouseButton.MiddleButton else 1
        col, row = self.canvas.cell_at(event.position().x(), event.position().y())
        self._call(self._click(col, row, button))
        event.accept()

    def keyPressEvent(self, event: QKeyEvent) -> None:
        key = event.text() or _qt_key_name(event)
        if key:
            self._call(self._press(key))
        super().keyPressEvent(event)

    def wheelEvent(self, event: QWheelEvent) -> None:
        """The chat scrolls. Only a focused, scrollable widget gets the wheel."""
        if not (self.hasFocus() and self._scrollable):
            event.ignore()
            return
        self._call(self._press("up" if event.angleDelta().y() > 0 else "down"))
        event.accept()

    def _show_failure(self, reason: str) -> None:
        short = " ".join(reason.split())[:GUI_FAILED_MAX_CHARS]
        self.canvas.set_message(f"{GUI_FAILED_PREFIX}{short}")

    def _boot(self) -> None:
        title = self._title
        code = self._code
        stop = self._stop

        def runner() -> None:
            loop = asyncio.new_event_loop()
            self._loop = loop
            asyncio.set_event_loop(loop)
            try:
                loop.run_until_complete(self._run_app(title, code, stop))
            except Exception as error:  # noqa: BLE001 - shown inline, never raised
                self._failed.emit(str(error) or type(error).__name__)
            finally:
                loop.close()

        self._thread = threading.Thread(target=runner, daemon=True)
        self._thread.start()

    async def _run_app(self, title: str, code: str, stop: threading.Event) -> None:
        app = _SurfaceApp(title, code)
        async with app.run_test(
            size=(GUI_INTERACTIVE_COLS, GUI_INTERACTIVE_ROWS)
        ) as pilot:
            self._pilot = pilot
            last: Frame = ()
            while not stop.is_set():
                frame = frame_strips(app)
                self._scrollable = _is_scrollable(app)
                if frame != last:
                    last = frame
                    self._frame.emit(frame)
                await asyncio.sleep(GUI_INTERACTIVE_TICK)

    async def _click(self, col: int, row: int, button: int) -> None:
        if self._pilot is None:
            return
        await self._pilot.click(offset=(col, row), button=button)

    async def _press(self, key: str) -> None:
        if self._pilot is None:
            return
        await self._pilot.press(key)

    def _call(self, coro) -> None:
        loop = self._loop
        if loop is None or loop.is_closed():
            coro.close()
            return
        asyncio.run_coroutine_threadsafe(coro, loop)


def _is_scrollable(app: App[None]) -> bool:
    return any(
        node.max_scroll_y > 0 for node in app.screen.walk_children(with_self=True)
    )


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
