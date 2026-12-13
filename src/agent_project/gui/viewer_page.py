"""The file viewer page: a rounded glass box that takes the place of the chat."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import QMargins, Qt, QTimer, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QHBoxLayout,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from agent_project.files.viewer import (
    EDITING_MODES,
    FILE_ERROR,
    FILE_MARKDOWN,
    FILE_SVG,
    MODE_SPLIT,
    OpenFile,
)
from agent_project.gui.code_editor import CodeEditor
from agent_project.gui.conflict_bar import ConflictBar
from agent_project.gui.live_diff import LiveDiff
from agent_project.gui.markdown_live import MarkdownLive
from agent_project.gui.panels import GlassPanel
from agent_project.gui.reading_keys import ReadingKeys
from agent_project.gui.split_consts import SPLIT_DEFAULT_RATIO
from agent_project.gui.split_view import SplitView
from agent_project.gui.svg_error import SvgError
from agent_project.gui.svg_view import SvgView
from agent_project.gui.theme import TOKENS
from agent_project.gui.viewer_body import build_body
from agent_project.gui.viewer_consts import (
    BODY_NAME,
    EDITOR_KINDS,
    NEXT_TICK_MS,
    VIEWER_BACK,
)
from agent_project.gui.zoom_consts import KEY_ACTUAL, KEY_FIT
from agent_project.gui.zoom_view import ZoomView

_READING_BODIES = (QAbstractScrollArea, ZoomView, SvgError)


class ViewerPage(QWidget):
    """Margins stay put; the content scrolls inside the box."""

    back_requested = Signal()
    modified_changed = Signal(bool)
    scrolled = Signal()
    content_changed = Signal()
    typing_attempted = Signal()
    editing_requested = Signal()
    split_ratio_changed = Signal(float)

    def __init__(self) -> None:
        super().__init__()
        self._body: QWidget | None = None
        self._edit: CodeEditor | None = None
        self._live: LiveDiff | None = None
        self.keys = ReadingKeys(self, self._reading)
        self.keys.attempted.connect(self.typing_attempted)
        self._markdown_live = MarkdownLive(self)
        self._markdown_live.finished.connect(self.content_changed)
        self._shown: OpenFile | None = None
        self._line_numbers = False
        self._split: SplitView | None = None
        self._split_ratio = SPLIT_DEFAULT_RATIO
        self._sync_scroll = True
        self._top = 0
        self._bottom = 0
        self.back_button = QPushButton(VIEWER_BACK)
        self.back_button.setObjectName("pill")
        self.back_button.clicked.connect(self.back_requested.emit)
        header = QHBoxLayout()
        header.addWidget(self.back_button)
        header.addStretch(1)
        self.box = GlassPanel(TOKENS.radii.panel)
        self._box_layout = QVBoxLayout(self.box)
        inner = TOKENS.spacing.md
        self._box_layout.setContentsMargins(inner, inner, inner, inner)
        self._box_layout.setSpacing(TOKENS.spacing.sm)
        self._box_layout.addLayout(header)
        self.conflict_bar = ConflictBar()
        self._box_layout.addWidget(self.conflict_bar)
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(self._margin())
        self._layout.addWidget(self.box)
        self._fit_key = QShortcut(QKeySequence(KEY_FIT), self, self.zoom_fit)
        self._actual_key = QShortcut(QKeySequence(KEY_ACTUAL), self, self.zoom_actual)

    def _margin(self) -> QMargins:
        side = TOKENS.spacing.lg
        return QMargins(side, self._top + side, side, self._bottom + side)

    def set_top_inset(self, top: int) -> None:
        """Keep the box clear of the window's top bar."""
        self._top = top
        self._layout.setContentsMargins(self._margin())

    def set_bottom_inset(self, bottom: int) -> None:
        """Keep the box clear of the quick-actions panel that floats below it."""
        self._bottom = bottom
        self._layout.setContentsMargins(self._margin())

    def set_line_numbers(self, on: bool) -> None:
        """The gutter for the monospace views. Markdown Reading has none."""
        self._line_numbers = on
        if self._edit is not None:
            self._edit.set_line_numbers(on)

    def show_file(self, opened: OpenFile, text: str, data: bytes = b"") -> None:
        """Swap in the body for this file. Text files keep one editor for life."""
        self.clear()
        if opened.kind not in EDITOR_KINDS or opened.message:
            self._place(build_body(opened, text, data))
            return
        self._edit = CodeEditor()
        self._edit.load(text)
        self._edit.set_line_numbers(self._line_numbers)
        self._edit.installEventFilter(self.keys)
        self._live = LiveDiff(self._edit)
        self._live.finished.connect(self.content_changed)
        self._edit.textChanged.connect(self.content_changed)
        self._edit.document().modificationChanged.connect(self.modified_changed)
        self.show_mode(opened)

    def show_mode(self, opened: OpenFile) -> None:
        """Reading or Editing for the open text file. Text and scroll stay put."""
        edit = self._edit
        if edit is None:
            return
        self._shown = opened
        editing = opened.mode in EDITING_MODES
        before = self._body
        ratio = self._scroll_ratio()
        self._release_body()
        body = self._body_for(opened, editing)
        self._place(body)
        if before is not body:
            QTimer.singleShot(NEXT_TICK_MS, body, lambda: self._set_scroll(ratio))
        if editing:
            edit.setFocus()

    def _body_for(self, opened: OpenFile, editing: bool) -> QWidget:
        """The editor to type in, or the rendering that stands for the source."""
        source = self.text() or ""
        if opened.mode == MODE_SPLIT:
            return self._split_body(opened)
        if editing:
            return self._source_editor(True)
        if opened.kind == FILE_MARKDOWN:
            return build_body(opened, source)
        if opened.kind == FILE_SVG:
            return self._svg_body(source)
        return self._source_editor(False)

    def _split_body(self, opened: OpenFile) -> SplitView:
        edit = self._edit
        assert edit is not None
        edit.set_editing(True)
        edit.setObjectName(BODY_NAME)
        view = SplitView(edit, opened, self._split_ratio, self._sync_scroll)
        view.ratio_changed.connect(self._split_moved)
        self._split = view
        return view

    def _split_moved(self, ratio: float) -> None:
        self._split_ratio = ratio
        self.split_ratio_changed.emit(ratio)

    def set_split_ratio(self, ratio: float) -> None:
        """The share of the width the source pane gets in Split."""
        self._split_ratio = ratio
        if self._split is not None:
            self._split.set_ratio(ratio)

    def set_sync_scroll(self, on: bool) -> None:
        """Whether scrolling one pane of Split scrolls the other."""
        self._sync_scroll = on
        if self._split is not None:
            self._split.set_sync_scroll(on)

    def split_view(self) -> SplitView | None:
        return self._split

    def _source_editor(self, editing: bool) -> CodeEditor:
        edit = self._edit
        assert edit is not None
        edit.set_editing(editing)
        edit.setObjectName(BODY_NAME)
        return edit

    def _svg_body(self, source: str) -> QWidget:
        view = SvgView(source)
        if view.problem is None:
            return view
        view.deleteLater()
        pane = SvgError(view.problem)
        pane.edit_requested.connect(self.editing_requested)
        return pane

    def editor(self) -> CodeEditor | None:
        """The text box of a text file, whether or not it is on show."""
        return self._edit

    def text(self) -> str | None:
        """The buffer as the editor holds it, or None for a file with no text."""
        if self._edit is None:
            return None
        return self._edit.toPlainText()

    def note_path(self, opened: OpenFile) -> None:
        """The file moved. The editor text stays under the new name."""
        if self._shown is None:
            return
        self._shown = replace(
            self._shown, virtual=opened.virtual, real=opened.real, name=opened.name
        )

    def show_placeholder(self, message: str) -> None:
        """The file is gone. The editor and its text stay, so unsaved edits stay too."""
        shown = self._shown
        if shown is None or self._edit is None:
            return
        self._release_body()
        notice = replace(shown, kind=FILE_ERROR, message=message)
        self._place(build_body(notice, ""))

    def apply_text(self, text: str) -> None:
        """Bring the buffer to `text`, clean, playing the change if it can be seen."""
        if self._live is None or self._edit is None:
            return
        old = self._edit.toPlainText()
        self._live.apply(text)
        if self._split is not None:
            self._split.refresh()
            return
        if self._body is self._edit or self._shown is None:
            return
        if self._shown.kind == FILE_MARKDOWN and isinstance(self._body, QScrollArea):
            self._markdown_live.play(self._body, old, self._edit.toPlainText())
            return
        self.show_mode(self._shown)

    def live_running(self) -> bool:
        editor_plays = self._live is not None and self._live.running()
        return editor_plays or self._markdown_live.running()

    def mark_clean(self) -> None:
        """The buffer is what is on disk now."""
        if self._edit is not None:
            self._edit.document().setModified(False)

    def body(self) -> QWidget | None:
        return self._body

    def zoom_view(self) -> ZoomView | None:
        """The picture on show, when the body is one."""
        if isinstance(self._body, ZoomView):
            return self._body
        return None

    def zoom_fit(self) -> None:
        view = self.zoom_view()
        if view is not None:
            view.fit()

    def zoom_actual(self) -> None:
        view = self.zoom_view()
        if view is not None:
            view.actual_size()

    def clear(self) -> None:
        self.conflict_bar.close_bar()
        self._release_body()
        self._live = None
        self._shown = None
        if self._edit is None:
            return
        self._edit.document().modificationChanged.disconnect(self.modified_changed)
        self._edit.deleteLater()
        self._edit = None

    def _place(self, body: QWidget) -> None:
        body.setObjectName(BODY_NAME)
        self._body = body
        self._box_layout.addWidget(body, 1)
        body.show()
        for watched in self._key_targets(body):
            watched.installEventFilter(self.keys)
        bar = self._bar()
        if bar is not None:
            bar.valueChanged.connect(self.scrolled, Qt.ConnectionType.UniqueConnection)
        self.content_changed.emit()

    @staticmethod
    def _key_targets(body: QWidget) -> list[QWidget]:
        """The body and the parts of it that can hold the keyboard focus."""
        if not isinstance(body, QAbstractScrollArea):
            return [body]
        inner = body.widget() if hasattr(body, "widget") else None
        return [body, body.viewport(), *([inner] if inner is not None else [])]

    def _reading(self) -> bool:
        """A text or markdown file is on show and is not in Editing mode."""
        shown = self._shown
        if shown is None or self._edit is None or shown.mode in EDITING_MODES:
            return False
        return isinstance(self._body, _READING_BODIES)

    def _release_body(self) -> None:
        """Take the body off the page. The editor is kept, anything else dropped."""
        self._markdown_live.finish()
        body = self._body
        if body is None:
            return
        self._body = None
        if isinstance(body, SplitView):
            self._split = None
            body.release_editor()
        body.setParent(None)
        if body is not self._edit:
            body.deleteLater()

    def _scroll_ratio(self) -> float:
        bar = self._bar()
        if bar is None or bar.maximum() <= 0:
            return 0.0
        return bar.value() / bar.maximum()

    def _set_scroll(self, ratio: float) -> None:
        bar = self._bar()
        if bar is not None:
            bar.setValue(round(bar.maximum() * ratio))

    def _bar(self):
        if isinstance(self._body, SplitView) and self._edit is not None:
            return self._edit.verticalScrollBar()
        if not isinstance(self._body, QAbstractScrollArea):
            return None
        return self._body.verticalScrollBar()
