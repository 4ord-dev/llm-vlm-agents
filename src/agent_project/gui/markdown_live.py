"""Play a change on the rendered markdown of an open file.

The label keeps its place and scroll. Its new text is set at once; a layer over
the viewport then shows the changed blocks the way the text box does: removed
blocks rise and fade red, new blocks appear green, the rest slide into place.
Still motion sets the text and creates nothing.
"""

from __future__ import annotations

import shiboken6
from PySide6.QtCore import QEasingCurve, QEvent, QObject, QRect, Qt, Signal
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsOpacityEffect,
    QLabel,
    QScrollArea,
)

from agent_project.gui.diff_overlay import DiffOverlay, Ghost, Strip, total_ms
from agent_project.gui.markdown_blocks import BlockPlan, lay_out, plan_change
from agent_project.gui.motion import animate, is_still
from agent_project.gui.viewer_consts import LIVE_DIFF_KEY

_HIDDEN = 0.0
_ELIDE = Qt.TextElideMode.ElideRight


class MarkdownLive(QObject):
    """One per viewer page. `play` is the only way in."""

    finished = Signal()

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._overlay: DiffOverlay | None = None
        self._animation = None
        self._label: QLabel | None = None

    def running(self) -> bool:
        return self._overlay is not None

    def finish(self) -> None:
        """Stop at once: the real label comes back, the layer goes."""
        overlay, self._overlay = self._overlay, None
        label, self._label = self._label, None
        animation, self._animation = self._animation, None
        if animation is not None and shiboken6.isValid(animation):
            animation.stop()
        if label is not None and shiboken6.isValid(label):
            label.setGraphicsEffect(None)
        if overlay is not None and shiboken6.isValid(overlay):
            overlay.hide()
            overlay.deleteLater()
            self.finished.emit()

    def play(self, scroll: QScrollArea, old: str, new: str) -> None:
        """Show `new` in the label of `scroll`, playing what changed from `old`."""
        self.finish()
        label = scroll.widget()
        if not isinstance(label, QLabel):
            return
        if is_still() or not scroll.isVisible():
            label.setText(new)
            return
        viewport = scroll.viewport()
        width = label.contentsRect().width()
        before = lay_out(old, label.font(), width)
        after = lay_out(new, label.font(), width)
        plan = plan_change(before, after)
        label.setText(new)
        if not plan.changed():
            return
        QApplication.sendPostedEvents(None, QEvent.Type.LayoutRequest)
        origin = viewport.mapFrom(label, label.contentsRect().topLeft())
        picture = viewport.grab()
        overlay = DiffOverlay(
            viewport,
            picture,
            self._ghosts(plan, label, origin.x(), origin.y(), width),
            self._strips(plan, origin.y(), viewport.width(), viewport.height()),
            label.font(),
        )
        effect = QGraphicsOpacityEffect(label)
        effect.setOpacity(_HIDDEN)
        label.setGraphicsEffect(effect)
        self._overlay, self._label = overlay, label
        overlay.show()
        overlay.set_time(0.0)
        scroll.verticalScrollBar().valueChanged.connect(
            self._on_scroll, Qt.ConnectionType.UniqueConnection
        )
        duration = total_ms(bool(plan.removed))
        self._animation = animate(
            overlay,
            0.0,
            float(duration),
            overlay.set_time,
            duration,
            self.finish,
            LIVE_DIFF_KEY,
            QEasingCurve.Type.Linear,
        )
        if self._animation is None:
            self.finish()

    def _on_scroll(self, _value: int) -> None:
        self.finish()

    @staticmethod
    def _ghosts(
        plan: BlockPlan, label: QLabel, left: int, top: int, width: int
    ) -> list[Ghost]:
        metrics = label.fontMetrics()
        ghosts = []
        for block in plan.removed:
            text = metrics.elidedText(block.text, _ELIDE, width)
            ghosts.append(
                Ghost(QRect(left, top + block.top, width, block.height), text)
            )
        return ghosts

    @staticmethod
    def _strips(plan: BlockPlan, top: int, width: int, height: int) -> list[Strip]:
        """One band per new block, from its top to the top of the next one."""
        strips: list[Strip] = []
        edges = [top + item.block.top for item in plan.placed]
        starts = [0, *edges]
        ends = [*edges, height]
        shifts = [(0, False), *[(item.dy, item.fresh) for item in plan.placed]]
        for start, end, (dy, fresh) in zip(starts, ends, shifts, strict=True):
            first, last = max(start, 0), min(end, height)
            if last > first:
                strips.append(Strip(0, width, first, last - first, 0, dy, fresh))
        return strips
