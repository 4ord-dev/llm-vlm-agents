"""Source editor on the left, live preview on the right, a divider between them."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import QScrollBar, QSplitter

from agent_project.files.viewer import OpenFile
from agent_project.gui.code_editor import CodeEditor
from agent_project.gui.split_consts import (
    SPLIT_DEBOUNCE_MS,
    SPLIT_HANDLE_PX,
    SPLIT_MIN_PANE_PX,
    SPLIT_RATIO_SCALE,
)
from agent_project.gui.split_preview import SplitPreview


def set_bar_ratio(bar: QScrollBar, ratio: float) -> None:
    """Move `bar` to the same fraction of its range."""
    bar.setValue(round(bar.maximum() * ratio))


def bar_ratio(bar: QScrollBar) -> float:
    """How far `bar` is through its range, 0 to 1."""
    if bar.maximum() <= 0:
        return 0.0
    return bar.value() / bar.maximum()


class SplitView(QSplitter):
    """The editor is lent by the page and handed back by `release_editor`."""

    ratio_changed = Signal(float)

    def __init__(
        self,
        editor: CodeEditor,
        opened: OpenFile,
        ratio: float,
        sync_scroll: bool,
    ) -> None:
        super().__init__(Qt.Orientation.Horizontal)
        self._editor: CodeEditor | None = editor
        self._sync = sync_scroll
        self._syncing = False
        self.preview = SplitPreview(opened, editor.toPlainText())
        self.setChildrenCollapsible(False)
        self.setHandleWidth(SPLIT_HANDLE_PX)
        for pane in (editor, self.preview):
            pane.setMinimumWidth(SPLIT_MIN_PANE_PX)
            self.addWidget(pane)
        self.set_ratio(ratio)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(SPLIT_DEBOUNCE_MS)
        self._timer.timeout.connect(self.refresh)
        editor.textChanged.connect(self._timer.start)
        editor.verticalScrollBar().valueChanged.connect(self._source_scrolled)
        bar = self.preview.scroll_bar()
        if bar is not None:
            bar.valueChanged.connect(self._preview_scrolled)
        self.splitterMoved.connect(self._moved)

    def ratio(self) -> float:
        """The share of the width the source pane has."""
        sizes = self.sizes()
        total = sum(sizes)
        if total <= 0:
            return 0.0
        return sizes[0] / total

    def set_ratio(self, ratio: float) -> None:
        source = round(ratio * SPLIT_RATIO_SCALE)
        self.setSizes([source, SPLIT_RATIO_SCALE - source])

    def set_sync_scroll(self, on: bool) -> None:
        self._sync = on

    def pending(self) -> bool:
        """An edit is waiting for the debounce."""
        return self._timer.isActive()

    def refresh(self) -> None:
        """Bring the preview up to the source now."""
        self._timer.stop()
        if self._editor is not None:
            self.preview.update_text(self._editor.toPlainText())

    def release_editor(self) -> CodeEditor | None:
        """Take the editor out so it can live on without this view."""
        editor = self._editor
        if editor is None:
            return None
        self._editor = None
        self._timer.stop()
        editor.textChanged.disconnect(self._timer.start)
        editor.verticalScrollBar().valueChanged.disconnect(self._source_scrolled)
        editor.setMinimumWidth(0)
        editor.setParent(None)
        return editor

    def _moved(self, _pos: int, _index: int) -> None:
        self.ratio_changed.emit(self.ratio())

    def _source_scrolled(self) -> None:
        bar = self.preview.scroll_bar()
        if self._editor is None:
            return
        self._follow(self._editor.verticalScrollBar(), bar)

    def _preview_scrolled(self) -> None:
        bar = self.preview.scroll_bar()
        if self._editor is None or bar is None:
            return
        self._follow(bar, self._editor.verticalScrollBar())

    def _follow(self, mover: QScrollBar, other: QScrollBar | None) -> None:
        if not self._sync or self._syncing or other is None:
            return
        self._syncing = True
        try:
            set_bar_ratio(other, bar_ratio(mover))
        finally:
            self._syncing = False
