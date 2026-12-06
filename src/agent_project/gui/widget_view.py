"""Native Qt rendering of a validated widget spec. GUI thread only, no timers."""

from __future__ import annotations

import json
from collections.abc import Callable

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QWheelEvent
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QProgressBar,
    QPushButton,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_CHAT_AGENT_TITLE,
    GUI_WIDGET_ERROR_MAX_CHARS,
    GUI_WIDGET_GRID_CELL_PX,
    GUI_WIDGET_PROGRESS_STEPS,
    GUI_WIDGET_SLIDER_VALUE_CHARS,
    HIDE_CODE_LABEL,
    SHOW_CODE_LABEL,
    WIDGET_EMPTY_LIST_TEXT,
    WIDGET_FIX_PROMPT,
)
from agent_project.gui.error_bubble import ErrorBubble
from agent_project.widget_check import validate_spec
from agent_project.widget_expr import ExprError
from agent_project.widget_runtime import WidgetError, WidgetRuntime
from agent_project.widget_spec import (
    ButtonNode,
    ColumnNode,
    DividerNode,
    GridNode,
    HeadingNode,
    InputNode,
    ListNode,
    Node,
    ProgressNode,
    RowNode,
    SelectNode,
    SliderNode,
    TextNode,
    ToggleNode,
)


class NoWheelSlider(QSlider):
    """Lets the wheel scroll the chat instead of changing the value."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class NoWheelCombo(QComboBox):
    """Lets the wheel scroll the chat instead of changing the choice."""

    def wheelEvent(self, event: QWheelEvent) -> None:
        event.ignore()


class WidgetCard(QFrame):
    """A live widget in the chat, drawn from a spec with native controls."""

    fix_requested = Signal(str)

    def __init__(self, title: str, spec_data: dict) -> None:
        super().__init__()
        self.setObjectName("interactive-message")
        self.title = title.strip() or "Widget"
        self._spec_data = spec_data
        self._runtime: WidgetRuntime | None = None
        self._updaters: list[tuple[str, Callable[[], None]]] = []
        self._syncing = False
        self._error: ErrorBubble | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 8, 12, 12)
        layout.setSpacing(8)
        heading = QLabel(GUI_CHAT_AGENT_TITLE)
        heading.setObjectName("bubble-title")
        layout.addWidget(heading)
        layout.addWidget(QLabel(self.title))
        self._stage = QWidget()
        self._stage_layout = QVBoxLayout(self._stage)
        self._stage_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._stage)
        self._message = QLabel()
        self._message.setObjectName("hint")
        self._message.setWordWrap(True)
        self._message.hide()
        layout.addWidget(self._message)
        self._rows = layout
        self._toggle = QPushButton(SHOW_CODE_LABEL)
        self._toggle.setObjectName("show-code")
        self._toggle.clicked.connect(self._flip_code)
        layout.addWidget(self._toggle, 0, Qt.AlignmentFlag.AlignLeft)
        self._code = QPlainTextEdit(json.dumps(spec_data, indent=2))
        self._code.setObjectName("code")
        self._code.setReadOnly(True)
        self._code.hide()
        layout.addWidget(self._code)
        self._start()

    @property
    def has_error(self) -> bool:
        return self._error is not None

    @property
    def runtime(self) -> WidgetRuntime | None:
        return self._runtime

    def _flip_code(self) -> None:
        shown = not self._code.isVisible()
        self._code.setVisible(shown)
        self._toggle.setText(HIDE_CODE_LABEL if shown else SHOW_CODE_LABEL)

    def _start(self) -> None:
        self._clear_stage()
        self._updaters = []
        self._message.hide()
        spec, errors = validate_spec(self._spec_data)
        if spec is None:
            self._show_error("; ".join(errors))
            return
        self._runtime = WidgetRuntime(spec)
        self._stage_layout.addWidget(self._build(spec.root, "root"))
        try:
            self._refresh()
        except WidgetError as error:
            self._show_error(str(error))

    def _clear_stage(self) -> None:
        while self._stage_layout.count():
            item = self._stage_layout.takeAt(0)
            if item.widget() is not None:
                item.widget().deleteLater()

    def _show_error(self, reason: str) -> None:
        short = " ".join(reason.split())[:GUI_WIDGET_ERROR_MAX_CHARS]
        self._stage.hide()
        self._drop_error()
        bubble = ErrorBubble(f"Widget failed: {short}", False, can_fix=True)
        bubble.retry.connect(self._retry)
        bubble.fix.connect(lambda: self._request_fix(short))
        self._rows.insertWidget(self._rows.indexOf(self._stage) + 1, bubble)
        self._error = bubble

    def _drop_error(self) -> None:
        if self._error is None:
            return
        self._error.deleteLater()
        self._error = None

    def _retry(self) -> None:
        self._drop_error()
        self._stage.show()
        self._start()

    def _request_fix(self, reason: str) -> None:
        self.fix_requested.emit(
            WIDGET_FIX_PROMPT.format(title=self.title, error=reason)
        )

    def _dispatch(self, path: str, event: str, value: object = None) -> None:
        if self._runtime is None or self._syncing:
            return
        try:
            messages = self._runtime.dispatch(path, event, value)
            self._refresh()
        except WidgetError as error:
            self._show_error(str(error))
            return
        self._message.setText("\n".join(messages))
        self._message.setVisible(bool(messages))

    def _refresh(self) -> None:
        self._syncing = True
        try:
            for path, update in self._updaters:
                self._run_updater(path, update)
        finally:
            self._syncing = False

    @staticmethod
    def _run_updater(path: str, update: Callable[[], None]) -> None:
        try:
            update()
        except WidgetError as error:
            raise WidgetError(error.message, error.location or path) from error
        except ExprError as error:
            raise WidgetError(str(error), path) from error

    def _watch(self, path: str, update: Callable[[], None]) -> None:
        self._updaters.append((path, update))

    @property
    def _live(self) -> WidgetRuntime:
        if self._runtime is None:
            raise WidgetError("The widget is not running.")
        return self._runtime

    def _build(self, node: Node, path: str) -> QWidget:
        match node:
            case ColumnNode() | RowNode():
                return self._container(node, path)
            case HeadingNode() | TextNode():
                return self._label(node, path)
            case ButtonNode():
                return self._button(node, path)
            case InputNode():
                return self._input(node, path)
            case SliderNode():
                return self._slider(node, path)
            case ToggleNode():
                return self._toggle_box(node, path)
            case SelectNode():
                return self._select(node, path)
            case ListNode():
                return self._list(node, path)
            case GridNode():
                return self._grid(node, path)
            case ProgressNode():
                return self._progress(node, path)
            case DividerNode():
                line = QFrame()
                line.setFrameShape(QFrame.Shape.HLine)
                return line
        raise WidgetError("Unsupported node.", path)

    def _container(self, node: ColumnNode | RowNode, path: str) -> QWidget:
        holder = QWidget()
        box = (
            QVBoxLayout(holder) if isinstance(node, ColumnNode) else QHBoxLayout(holder)
        )
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(node.gap)
        for index, child in enumerate(node.children):
            box.addWidget(self._build(child, f"{path}.children[{index}]"))
        if isinstance(node, RowNode):
            box.addStretch(1)
        return holder

    def _label(self, node: HeadingNode | TextNode, path: str) -> QWidget:
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)
        if isinstance(node, HeadingNode):
            font = label.font()
            font.setBold(True)
            font.setPointSize(font.pointSize() + 2)
            label.setFont(font)
        self._watch(path, lambda: label.setText(self._live.render(node.text)))
        return label

    def _button(self, node: ButtonNode, path: str) -> QWidget:
        button = QPushButton()
        button.setProperty("primary", node.style == "primary")
        button.clicked.connect(lambda: self._dispatch(path, "click"))
        self._watch(path, lambda: button.setText(self._live.render(node.label)))
        return button

    def _input(self, node: InputNode, path: str) -> QWidget:
        field = QLineEdit()
        field.setPlaceholderText(node.placeholder)
        field.textEdited.connect(lambda text: self._dispatch(path, "change", text))
        field.returnPressed.connect(
            lambda: self._dispatch(path, "submit", field.text())
        )

        def update() -> None:
            text = str(self._live.state[node.bind])
            if field.text() != text:
                field.setText(text)

        self._watch(path, update)
        return field

    def _slider(self, node: SliderNode, path: str) -> QWidget:
        steps = round((node.max - node.min) / node.step)
        slider = NoWheelSlider(Qt.Orientation.Horizontal)
        slider.setRange(0, steps)
        readout = QLabel()
        readout.setMinimumWidth(
            GUI_WIDGET_SLIDER_VALUE_CHARS * readout.fontMetrics().averageCharWidth()
        )
        slider.valueChanged.connect(
            lambda index: self._dispatch(path, "change", node.min + index * node.step)
        )

        def update() -> None:
            value = float(self._live.state[node.bind])
            index = min(max(round((value - node.min) / node.step), 0), steps)
            if slider.value() != index:
                slider.setValue(index)
            readout.setText(f"{value:g}")

        holder = QWidget()
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.addWidget(slider, 1)
        row.addWidget(readout)
        self._watch(path, update)
        return holder

    def _toggle_box(self, node: ToggleNode, path: str) -> QWidget:
        box = QCheckBox(node.label)
        box.toggled.connect(lambda on: self._dispatch(path, "change", on))
        self._watch(path, lambda: box.setChecked(bool(self._live.state[node.bind])))
        return box

    def _select(self, node: SelectNode, path: str) -> QWidget:
        combo = NoWheelCombo()
        combo.addItems(node.options)
        combo.currentTextChanged.connect(
            lambda text: self._dispatch(path, "change", text)
        )
        self._watch(
            path, lambda: combo.setCurrentText(str(self._live.state[node.bind]))
        )
        return combo

    def _list(self, node: ListNode, path: str) -> QWidget:
        label = QLabel()
        label.setTextFormat(Qt.TextFormat.PlainText)
        label.setWordWrap(True)

        def update() -> None:
            items = self._live.value_of(node.items)
            if not isinstance(items, list):
                raise WidgetError("items must evaluate to a list.", path)
            lines = [f"• {item}" for item in items]
            label.setText("\n".join(lines) or WIDGET_EMPTY_LIST_TEXT)

        self._watch(path, update)
        return label

    def _grid(self, node: GridNode, path: str) -> QWidget:
        holder = QWidget()
        layout = QGridLayout(holder)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        cells: dict[tuple[int, int], QPushButton] = {}
        for row in range(node.rows):
            for col in range(node.cols):
                cell = QPushButton()
                cell.setFixedSize(GUI_WIDGET_GRID_CELL_PX, GUI_WIDGET_GRID_CELL_PX)
                cell.clicked.connect(
                    lambda _=False, r=row, c=col: self._dispatch(path, "click", (r, c))
                )
                layout.addWidget(cell, row, col)
                cells[(row, col)] = cell

        def update() -> None:
            for (row, col), cell in cells.items():
                cell.setText(self._live.render(node.label, {"r": row, "c": col}))

        self._watch(path, update)
        return holder

    def _progress(self, node: ProgressNode, path: str) -> QWidget:
        bar = QProgressBar()
        bar.setRange(0, GUI_WIDGET_PROGRESS_STEPS)
        bar.setTextVisible(False)

        def update() -> None:
            value = self._live.value_of(node.value)
            if isinstance(value, bool) or not isinstance(value, int | float):
                raise WidgetError("value must evaluate to a number.", path)
            share = min(max(value / node.max, 0.0), 1.0)
            bar.setValue(round(share * GUI_WIDGET_PROGRESS_STEPS))

        self._watch(path, update)
        return bar
