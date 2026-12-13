"""Bring the text box up to a new version of the file, and show what changed.

The new text goes into the document at once, as one undo step made of small
edits, so the caret and the scroll position stay where they were. Then a layer
plays the change. With motion still, or a huge diff, only the text changes.
"""

from __future__ import annotations

from dataclasses import dataclass
from itertools import accumulate

import shiboken6
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QPoint, QRect, Signal
from PySide6.QtGui import QBrush, QColor, QTextCursor
from PySide6.QtWidgets import QTextEdit

from agent_project.files.diff import KIND_DELETE, DiffSpan, diff_text
from agent_project.gui.code_editor import CodeEditor, buffer_text
from agent_project.gui.diff_overlay import (
    DiffOverlay,
    Ghost,
    Strip,
    total_ms,
)
from agent_project.gui.motion import animate, is_still
from agent_project.gui.viewer_consts import LIVE_DIFF_KEY

_UTF16_LIMIT = 0x10000
_HIDDEN_TEXT = QBrush(QColor(0, 0, 0, 0))


@dataclass(frozen=True)
class _Move:
    """Where the text after a span was, and where it is now. Both in the view."""

    end: int
    dx: int
    dy: int


class _Units:
    """Python offsets (code points) to Qt positions (UTF-16 units)."""

    def __init__(self, text: str) -> None:
        self._same = all(ord(char) < _UTF16_LIMIT for char in text)
        self._starts = (
            []
            if self._same
            else [0, *accumulate(1 + (ord(char) >= _UTF16_LIMIT) for char in text)]
        )

    def at(self, offset: int) -> int:
        return offset if self._same else self._starts[offset]


class LiveDiff(QObject):
    """One per text box. `apply` is the only way in."""

    finished = Signal()

    def __init__(self, editor: CodeEditor) -> None:
        super().__init__(editor)
        self._editor = editor
        self._overlay: DiffOverlay | None = None
        self._animation = None
        self._applying = False
        editor.verticalScrollBar().valueChanged.connect(lambda _value: self.finish())
        editor.document().contentsChange.connect(self._on_contents_change)
        editor.viewport().installEventFilter(self)

    def running(self) -> bool:
        return self._overlay is not None

    def apply(self, text: str) -> None:
        """Make the buffer `text`, clean. The old buffer stays on the undo stack."""
        self.finish()
        editor = self._editor
        new = buffer_text(text)
        old = editor.toPlainText()
        if old == new:
            editor.document().setModified(False)
            return
        spans = diff_text(old, new)
        if spans is None:
            self._write(new, [DiffSpan(KIND_DELETE, 0, len(old), 0, len(new))], old)
            return
        if is_still() or not editor.isVisible():
            self._write(new, spans, old)
            return
        ghosts, olds = self._look_before(spans, old)
        self._write(new, spans, old)
        self._play(spans, ghosts, olds, new)

    def finish(self) -> None:
        """Stop playing at once: the real text comes back, the layer goes."""
        overlay, self._overlay = self._overlay, None
        if overlay is None:
            return
        animation, self._animation = self._animation, None
        if animation is not None and shiboken6.isValid(animation):
            animation.stop()
        overlay.hide()
        overlay.deleteLater()
        self._editor.setExtraSelections([])
        self.finished.emit()

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if event.type() == QEvent.Type.Resize:
            self.finish()
        return False

    def _on_contents_change(self, *_args: int) -> None:
        if not self._applying:
            self.finish()

    def _write(self, new: str, spans: list[DiffSpan], old: str) -> None:
        """Small edits, last first, inside one undo step. Then the buffer is clean."""
        editor = self._editor
        document = editor.document()
        before = _Units(old)
        after = _Units(new)
        bar = editor.verticalScrollBar()
        scroll = bar.value()
        self._applying = True
        cursor = QTextCursor(document)
        cursor.beginEditBlock()
        for span in reversed(spans):
            cursor.setPosition(before.at(span.old_start))
            cursor.setPosition(before.at(span.old_end), QTextCursor.MoveMode.KeepAnchor)
            cursor.insertText(new[span.new_start : span.new_end])
        cursor.endEditBlock()
        self._applying = False
        document.setModified(False)
        bar.setValue(scroll)
        self._keep_caret_inside(len(new), after)

    def _keep_caret_inside(self, length: int, units: _Units) -> None:
        cursor = self._editor.textCursor()
        last = units.at(length)
        if cursor.position() <= last and cursor.anchor() <= last:
            return
        cursor.setPosition(last)
        self._editor.setTextCursor(cursor)

    def _look_before(
        self, spans: list[DiffSpan], old: str
    ) -> tuple[list[Ghost], list[QPoint]]:
        """Ghosts of the text that will go, and where the text after each span is."""
        units = _Units(old)
        ghosts: list[Ghost] = []
        anchors: list[QPoint] = []
        for span in spans:
            ghosts.extend(
                self._ghosts(units.at(span.old_start), units.at(span.old_end))
            )
            anchors.append(self._point(units.at(span.old_end)))
        return ghosts, anchors

    def _play(
        self,
        spans: list[DiffSpan],
        ghosts: list[Ghost],
        olds: list[QPoint],
        new: str,
    ) -> None:
        units = _Units(new)
        moves = []
        for span, old_point in zip(spans, olds, strict=True):
            end = units.at(span.new_end)
            now = self._point(end)
            moves.append(_Move(end, old_point.x() - now.x(), old_point.y() - now.y()))
        fresh = [
            (units.at(span.new_start), units.at(span.new_end))
            for span in spans
            if span.new_end > span.new_start
        ]
        strips = self._strips(moves, fresh)
        editor = self._editor
        self._overlay = DiffOverlay(
            editor.viewport(),
            editor.viewport().grab(),
            ghosts,
            strips,
            editor.font(),
        )
        hidden = QTextEdit.ExtraSelection()
        hidden.cursor = QTextCursor(editor.document())
        hidden.cursor.select(QTextCursor.SelectionType.Document)
        hidden.format.setForeground(_HIDDEN_TEXT)
        editor.setExtraSelections([hidden])
        self._overlay.show()
        self._overlay.set_time(0.0)
        overlay = self._overlay
        self._animation = animate(
            overlay,
            0.0,
            float(total_ms(bool(ghosts))),
            overlay.set_time,
            total_ms(bool(ghosts)),
            self.finish,
            LIVE_DIFF_KEY,
            QEasingCurve.Type.Linear,
        )
        if self._animation is None:
            self.finish()

    def _strips(self, moves: list[_Move], fresh: list[tuple[int, int]]) -> list[Strip]:
        """Cut every line in view where the shift or the new text changes."""
        strips: list[Strip] = []
        width = self._editor.viewport().width()
        for block, top, height in self._editor.visible_lines():
            start = block.position()
            end = start + block.length() - 1
            carried = [move for move in moves if move.end <= start]
            dy = carried[-1].dy if carried else 0
            marks = self._marks(moves, fresh, start, end)
            x, dx, is_fresh = 0, 0, any(a < start < b for a, b in fresh)
            for position, kind, move in marks:
                edge = self._point(position).x()
                if edge > x:
                    strips.append(Strip(x, edge, top, height, dx, dy, is_fresh))
                    x = edge
                dx, dy, is_fresh = self._step(kind, move, dx, dy, is_fresh)
            strips.append(Strip(x, max(width, x), top, height, dx, dy, is_fresh))
        return [strip for strip in strips if strip.x_end > strip.x_start]

    @staticmethod
    def _marks(
        moves: list[_Move], fresh: list[tuple[int, int]], start: int, end: int
    ) -> list[tuple[int, str, _Move | None]]:
        marks: list[tuple[int, str, _Move | None]] = []
        for a, b in fresh:
            if start <= a <= end:
                marks.append((a, "begin", None))
            if start <= b <= end:
                marks.append((b, "stop", None))
        marks.extend(
            (move.end, "shift", move) for move in moves if start < move.end <= end
        )
        order = {"stop": 0, "shift": 1, "begin": 2}
        return sorted(marks, key=lambda mark: (mark[0], order[mark[1]]))

    @staticmethod
    def _step(
        kind: str, move: _Move | None, dx: int, dy: int, is_fresh: bool
    ) -> tuple[int, int, bool]:
        if kind == "begin":
            return dx, dy, True
        if kind == "stop":
            return dx, dy, False
        return move.dx, move.dy, is_fresh

    def _ghosts(self, start: int, end: int) -> list[Ghost]:
        """The text of `[start, end)` as one piece per line, where it is now."""
        document = self._editor.document()
        ghosts: list[Ghost] = []
        position = start
        while position < end:
            block = document.findBlock(position)
            line_end = block.position() + block.length() - 1
            stop = min(end, line_end)
            if stop > position:
                text = block.text()[
                    position - block.position() : stop - block.position()
                ]
                first = self._rect(position)
                ghosts.append(Ghost(first, text))
            position = line_end + 1
        return ghosts

    def _rect(self, position: int) -> QRect:
        cursor = QTextCursor(self._editor.document())
        cursor.setPosition(position)
        return self._editor.cursorRect(cursor)

    def _point(self, position: int) -> QPoint:
        return self._rect(position).topLeft()
