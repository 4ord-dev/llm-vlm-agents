"""Messenger-style chat transcript for the desktop window."""

from __future__ import annotations

import logging
import math
import os
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QEasingCurve, QEvent, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QTextDocument, QWheelEvent
from PySide6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from agent_project.agent import unwrap_goal
from agent_project.consts import (
    DEBUG_LAYOUT_ENV,
    GUI_BUBBLE_MAX_WIDTH,
    GUI_BUBBLE_MIN_WIDTH,
    GUI_CHAT_AGENT_TITLE,
    GUI_CHAT_YOU_TITLE,
    GUI_COPY_ACTION,
    GUI_DEBUG_SURPLUS_PX,
    GUI_FOLLOW_SLACK_PX,
    GUI_PRINT_EXPIRED,
    GUI_SHELL_RELAYOUT_MS,
    GUI_WHEEL_SCROLL_MS,
    GUI_WRAP_TOKEN_CHARS,
    WHEEL_NOTCH_UNITS,
)
from agent_project.gui.activity import ActivityPanel
from agent_project.gui.attach_bar import AttachStrip
from agent_project.gui.citations import CitationBar
from agent_project.gui.error_bubble import ErrorBubble
from agent_project.gui.file_card import FileCard
from agent_project.gui.grant_text import shown_system_line
from agent_project.gui.legacy_widget import LegacyWidgetCard
from agent_project.gui.motion import animate, message_appear
from agent_project.gui.print_card import PrintCard
from agent_project.gui.theme import TOKENS
from agent_project.gui.widget_view import WidgetCard
from agent_project.printing.spool import PrintJob, print_spool

_LOG = logging.getLogger(__name__)
_ZERO_WIDTH_SPACE = "\u200b"


class ChatBubble(QFrame):
    citation_opened = Signal(str)

    def __init__(
        self,
        title: str,
        body: str,
        *,
        outgoing: bool,
        cited: list[str] | None = None,
        fields: list[str] | None = None,
        tooltip_for: Callable[[str], str] | None = None,
    ) -> None:
        super().__init__()
        self.setObjectName("bubble-out" if outgoing else "bubble-in")
        self.setMinimumWidth(GUI_BUBBLE_MIN_WIDTH)
        self.setMaximumWidth(GUI_BUBBLE_MAX_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(
            TOKENS.spacing.lg, TOKENS.spacing.md, TOKENS.spacing.lg, TOKENS.spacing.sm
        )
        layout.setSpacing(TOKENS.spacing.xs)
        heading = QLabel(title)
        heading.setObjectName("bubble-title")
        text = MarkdownBody(body)
        layout.addWidget(heading)
        layout.addWidget(text)
        if cited or fields:
            bar = CitationBar(cited or [], fields or [], tooltip_for)
            bar.opened.connect(self.citation_opened)
            layout.addWidget(bar)
        self._body = body
        self.copy_button: QPushButton | None = None
        if not outgoing:
            self.copy_button = self._hover_copy()
            layout.addWidget(self.copy_button, 0, Qt.AlignmentFlag.AlignLeft)

    def _hover_copy(self) -> QPushButton:
        """A quiet Copy action that appears while the pointer is over the reply."""
        button = QPushButton(GUI_COPY_ACTION)
        button.setObjectName("hover-action")
        policy = button.sizePolicy()
        policy.setRetainSizeWhenHidden(True)
        button.setSizePolicy(policy)
        button.clicked.connect(lambda: QApplication.clipboard().setText(self._body))
        button.hide()
        return button

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt naming
        if self.copy_button is not None:
            self.copy_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802
        if self.copy_button is not None:
            self.copy_button.hide()
        super().leaveEvent(event)


class MarkdownBody(QLabel):
    """Markdown text that wraps to the bubble. No scroll area, no fixed height."""

    def __init__(self, source: str) -> None:
        super().__init__()
        self.setObjectName("bubble-body")
        self.setTextFormat(Qt.TextFormat.MarkdownText)
        self.setWordWrap(True)
        self.setOpenExternalLinks(True)
        self.setMargin(0)
        self.setTextInteractionFlags(
            Qt.TextInteractionFlag.TextSelectableByMouse
            | Qt.TextInteractionFlag.LinksAccessibleByMouse
        )
        self.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        self.setText(_breakable(source))

    def changeEvent(self, event: QEvent) -> None:  # noqa: N802 - Qt naming
        super().changeEvent(event)
        if event.type() in (QEvent.Type.FontChange, QEvent.Type.StyleChange):
            self.updateGeometry()

    def wheelEvent(self, event: QWheelEvent) -> None:
        """Never consume the wheel: the chat scrolls, the text stays put."""
        event.ignore()

    def sizeHint(self) -> QSize:
        """Natural width up to the bubble limit, so short replies stay compact."""
        document = QTextDocument()
        document.setDefaultFont(self.font())
        document.setMarkdown(self.text())
        width = min(math.ceil(document.idealWidth()), GUI_BUBBLE_MAX_WIDTH)
        return QSize(width, self.heightForWidth(width))


def _log_tall_body(body: MarkdownBody) -> None:
    """Debug aid: AGENTIC_DEBUG_LAYOUT=1 reports bodies taller than their text."""
    if not os.environ.get(DEBUG_LAYOUT_ENV):
        return
    surplus = body.height() - body.heightForWidth(body.width())
    if surplus > GUI_DEBUG_SURPLUS_PX:
        _LOG.warning("bubble body %d px taller than its text", surplus)


def _breakable(source: str) -> str:
    """Let QLabel wrap long unbroken tokens (URLs). Code fences stay as they are."""
    lines: list[str] = []
    in_fence = False
    for line in source.split("\n"):
        if line.lstrip().startswith("```"):
            in_fence = not in_fence
        if in_fence:
            lines.append(line)
            continue
        words = [_break_word(word) for word in line.split(" ")]
        lines.append(" ".join(words))
    return "\n".join(lines)


def _break_word(word: str) -> str:
    if len(word) <= GUI_WRAP_TOKEN_CHARS or "](" in word or word.startswith("<"):
        return word
    step = GUI_WRAP_TOKEN_CHARS
    return _ZERO_WIDTH_SPACE.join(
        word[start : start + step] for start in range(0, len(word), step)
    )


class ChatTranscript(QScrollArea):
    citation_opened = Signal(str)
    file_open_requested = Signal(str)
    retry_requested = Signal()
    settings_requested = Signal()
    widget_fix_requested = Signal(str)
    focus_released = Signal()
    empty_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.tooltip_for: Callable[[str], str] | None = None
        self.setObjectName("transcript")
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._host = QWidget()
        self._host.setObjectName("transcript-host")
        self._layout = QVBoxLayout(self._host)
        self._layout.setSpacing(TOKENS.spacing.md)
        self._insets = (0, 0)
        self._edges: tuple[int, int] | None = None
        self._center_column(self.width())
        self._layout.addStretch(1)
        self.setWidget(self._host)
        self._follow = True
        self._wheel_target: float | None = None
        self._replaying = False
        self._regeometry = QTimer(self)
        self._regeometry.setSingleShot(True)
        self._regeometry.setInterval(GUI_SHELL_RELAYOUT_MS)
        self._regeometry.timeout.connect(self._refresh_bodies)
        bar = self.verticalScrollBar()
        bar.rangeChanged.connect(self._range_changed)
        bar.rangeChanged.connect(lambda *_: self._center_column(self.width()))
        bar.actionTriggered.connect(self._user_scrolled)
        bar.sliderMoved.connect(self._user_scrolled)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().resizeEvent(event)
        self._center_column(event.size().width())
        self._regeometry.start()

    def _refresh_bodies(self) -> None:
        """Re-measure visible reply bodies after the column width settled."""
        for body in self._host.findChildren(MarkdownBody):
            body.updateGeometry()
            _log_tall_body(body)

    def set_insets(self, top: int, bottom: int) -> None:
        """Overlay heights: messages rest clear of them but scroll underneath."""
        self._insets = (top, bottom)
        self._center_column(self.width())

    def set_column_edges(self, left: int, right: int) -> None:
        """The composer's visible glass edges: replies line up with them."""
        self._edges = (left, right)
        self._center_column(self.width())

    def _side_margins(self, width: int) -> tuple[int, int]:
        if self._edges is None:
            side = max(TOKENS.spacing.lg, (width - TOKENS.layout.column_max_width) // 2)
            return side, side
        left, right = self._edges
        return left, max(self.viewport().width() - right, 0)

    def _center_column(self, width: int) -> None:
        """Line replies up with the composer, whatever the scrollbar does."""
        left, right = self._side_margins(width)
        margin = TOKENS.spacing.md
        top, bottom = self._insets
        clear_top = top + TOKENS.layout.edge_fade if top else margin
        wanted = (left, clear_top, right, bottom + margin)
        current = self._layout.contentsMargins()
        if wanted == (
            current.left(),
            current.top(),
            current.right(),
            current.bottom(),
        ):
            return
        self._layout.setContentsMargins(*wanted)

    def follow_bottom(self) -> None:
        """Jump to the end and keep following new content."""
        self._follow = True
        self._scroll_to_end()

    def wheelEvent(self, event: QWheelEvent) -> None:  # noqa: N802 - Qt naming
        """Trackpads pass straight through; wheel notches glide to their target."""
        steps = event.angleDelta().y()
        if not event.pixelDelta().isNull() or steps == 0:
            super().wheelEvent(event)
            return
        bar = self.verticalScrollBar()
        base = bar.value() if self._wheel_target is None else self._wheel_target
        lines = QApplication.wheelScrollLines() * bar.singleStep()
        target = base - steps / WHEEL_NOTCH_UNITS * lines
        self._wheel_target = min(max(target, bar.minimum()), bar.maximum())
        animate(
            self,
            bar.value(),
            self._wheel_target,
            self._glide_to,
            GUI_WHEEL_SCROLL_MS,
            on_done=self._glide_done,
            key="wheel",
            easing=QEasingCurve.Type.OutCubic,
        )
        event.accept()

    def _glide_to(self, value: float) -> None:
        self.verticalScrollBar().setValue(round(value))
        self._user_scrolled(0)

    def _glide_done(self) -> None:
        """A stopped glide (replaced by a newer step) keeps its target."""
        target = self._wheel_target
        if target is not None and self.verticalScrollBar().value() == round(target):
            self._wheel_target = None

    def _range_changed(self, _low: int, _high: int) -> None:
        """Fires after layout, so late height changes still reach the bottom."""
        if self._follow:
            self._scroll_to_end()

    def _user_scrolled(self, _value: int) -> None:
        bar = self.verticalScrollBar()
        self._follow = bar.maximum() - bar.value() <= GUI_FOLLOW_SLACK_PX

    def _scroll_to_end(self) -> None:
        bar = self.verticalScrollBar()
        bar.setValue(bar.maximum())

    def add_user(
        self,
        text: str,
        attachments: list[tuple[str, Path | None]] | None = None,
    ) -> None:
        self._follow = True
        if attachments:
            strip = AttachStrip(removable=False)
            strip.set_items(attachments)
            strip.opened.connect(self.citation_opened)
            self._add_block(strip, outgoing=True)
        if not text.strip():
            return
        bubble = ChatBubble(GUI_CHAT_YOU_TITLE, text, outgoing=True)
        self._add_row(bubble, outgoing=True)

    def add_agent(
        self,
        text: str,
        cited: list[str] | None = None,
        fields: list[str] | None = None,
    ) -> None:
        bubble = ChatBubble(
            GUI_CHAT_AGENT_TITLE,
            text,
            outgoing=False,
            cited=cited,
            fields=fields,
            tooltip_for=self.tooltip_for,
        )
        bubble.citation_opened.connect(self.citation_opened)
        self._add_row(bubble, outgoing=False)

    def add_activity(self) -> ActivityPanel:
        panel = ActivityPanel()
        self._add_block(panel, outgoing=False)
        return panel

    def add_error(self, message: str, settings_hint: bool) -> ErrorBubble:
        bubble = ErrorBubble(message, settings_hint)
        bubble.retry.connect(self.retry_requested)
        bubble.open_settings.connect(self.settings_requested)
        self._add_block(bubble, outgoing=False)
        return bubble

    def add_widget(self, title: str, spec: dict) -> WidgetCard:
        card = WidgetCard(title, spec)
        card.fix_requested.connect(self.widget_fix_requested)
        card.focus_released.connect(self.focus_released)
        self._add_block(card, outgoing=False)
        return card

    def add_card(self, card: QWidget) -> None:
        """Any finished card widget, shown as an agent block."""
        self._add_block(card, outgoing=False)

    def add_system_line(self, text: str) -> None:
        """A quiet note in the flow: no bubble, no avatar."""
        line = QLabel(shown_system_line(text))
        line.setObjectName("system-line")
        line.setWordWrap(True)
        self._add_block(line, outgoing=False)

    def add_legacy_widget(self, title: str, code: str) -> None:
        self._add_block(LegacyWidgetCard(title, code), outgoing=False)

    def clear_messages(self) -> None:
        self._follow = True
        while self._layout.count() > 1:
            item = self._layout.takeAt(0)
            widget = item.widget()
            if widget is not None:
                widget.deleteLater()
        self.empty_changed.emit(True)

    def is_empty(self) -> bool:
        return self._layout.count() <= 1

    def replay(self, turns: list[dict], messages: list[dict]) -> None:
        self._replaying = True
        try:
            self._replay(turns, messages)
        finally:
            self._replaying = False

    def _replay(self, turns: list[dict], messages: list[dict]) -> None:
        self.clear_messages()
        if turns:
            for turn in turns:
                goal = str(turn.get("goal") or "").strip()
                answer = str(turn.get("answer") or "").strip()
                attached = turn.get("attachments") or []
                if goal or attached:
                    self.add_user(goal, _replay_attachments(attached))
                for item in turn.get("interactive") or []:
                    self._replay_widget(item)
                saved = turn.get("steps")
                if isinstance(saved, list):
                    panel = self.add_activity()
                    panel.show_saved(
                        saved,
                        int(turn.get("step_count") or 0),
                        float(turn.get("elapsed_s") or 0),
                    )
                for line in _string_list(turn.get("grants")):
                    self.add_system_line(line)
                for line in _string_list(turn.get("notices")):
                    self.add_system_line(line)
                if answer:
                    self.add_agent(
                        answer,
                        _string_list(turn.get("cited")),
                        _string_list(turn.get("image_fields")),
                    )
            return
        for message in messages:
            role = str(message.get("role") or "")
            body = _message_text(message)
            if not body:
                continue
            if role == "user":
                words = unwrap_goal(body).strip()
                if words:
                    self.add_user(words)
            elif role == "assistant":
                self.add_agent(body)

    def _replay_widget(self, item: object) -> None:
        if not isinstance(item, dict):
            return
        if item.get("kind") == "file":
            card = FileCard(
                str(item.get("path") or ""),
                str(item.get("file_kind") or ""),
                str(item.get("detail") or ""),
            )
            card.open_requested.connect(self.file_open_requested)
            self.add_card(card)
            return
        if item.get("kind") == "print":
            self.add_card(_replay_print(item))
            return
        title = str(item.get("title") or "Widget")
        spec = item.get("spec")
        if isinstance(spec, dict):
            self.add_widget(title, spec)
            return
        if item.get("code"):
            self.add_legacy_widget(title, str(item["code"]))

    def _add_row(self, bubble: ChatBubble, *, outgoing: bool) -> None:
        row = QWidget()
        row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        if outgoing:
            layout.addStretch(1)
            layout.addWidget(bubble, 0, Qt.AlignmentFlag.AlignRight)
        else:
            layout.addWidget(bubble, 0, Qt.AlignmentFlag.AlignLeft)
            layout.addStretch(1)
        self._insert(row)

    def _add_block(self, widget: QWidget, *, outgoing: bool) -> None:
        row = QWidget()
        row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Minimum)
        layout = QHBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        if outgoing:
            layout.addStretch(1)
            layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignRight)
        else:
            layout.addWidget(widget, 1)
        self._insert(row)

    def _insert(self, row: QWidget) -> None:
        was_empty = self.is_empty()
        self._layout.insertWidget(self._layout.count() - 1, row)
        if not self._replaying:
            message_appear(row)
        if was_empty:
            self.empty_changed.emit(False)
        if self._follow:
            QTimer.singleShot(0, self, self._scroll_to_end)


def _replay_print(item: dict) -> PrintCard:
    """A past print, read-only. Allow and Cancel stay disconnected."""
    print_id = str(item.get("print_id") or "")
    found = print_spool().get(print_id)
    job = PrintJob(
        print_id=print_id,
        title=str(item.get("title") or ""),
        pdf_path=found.pdf_path if found is not None else Path(),
        preview_path=found.preview_path if found is not None else None,
        pages=int(item.get("pages") or 0),
        paper=str(item.get("paper") or ""),
        printer=str(item.get("printer") or ""),
        printer_name=str(item.get("printer_name") or ""),
        copies=int(item.get("copies") or 1),
        result=str(item.get("result") or ""),
        job_id=str(item.get("job_id") or ""),
    )
    card = PrintCard(job, [])
    card.expire(
        str(item.get("status") or "") or GUI_PRINT_EXPIRED,
        str(item.get("status_tone") or ""),
    )
    return card


def _string_list(raw: object) -> list[str]:
    if not isinstance(raw, list):
        return []
    return [str(item) for item in raw]


def _replay_attachments(raw: object) -> list[tuple[str, Path | None]]:
    items: list[tuple[str, Path | None]] = []
    if not isinstance(raw, list):
        return items
    for entry in raw:
        if isinstance(entry, str):
            items.append((entry, None))
            continue
        if not isinstance(entry, dict):
            continue
        virtual = str(entry.get("virtual") or "")
        if not virtual:
            continue
        host_raw = entry.get("host")
        host = Path(str(host_raw)) if host_raw else None
        items.append((virtual, host))
    return items


def _message_text(message: dict) -> str:
    content = message.get("content")
    if isinstance(content, str):
        return content.strip()
    if not isinstance(content, list):
        return ""
    parts: list[str] = []
    for part in content:
        if isinstance(part, dict) and part.get("type") == "text":
            parts.append(str(part.get("text") or ""))
    return "\n".join(parts).strip()
