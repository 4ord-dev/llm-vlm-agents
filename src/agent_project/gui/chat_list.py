"""Chats page of the side dock: search field and chats grouped by day."""

from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QPoint, QSize, Qt, Signal
from PySide6.QtWidgets import (
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import (
    GUI_CHAT_SEARCH_PLACEHOLDER,
    GUI_DELETE_ACTION,
    GUI_RENAME_ACTION,
    NEW_CHAT_TITLE,
)
from agent_project.gui.chat_groups import group_chats
from agent_project.gui.popups import GlassMenu
from agent_project.gui.theme import TOKENS

# QListWidget::item pads each row by spacing.sm on top and bottom (theme.py).
ITEM_PAD = 2 * TOKENS.spacing.sm + TOKENS.spacing.xs


class ChatListPanel(QWidget):
    opened = Signal(str)
    rename_requested = Signal(str)
    delete_requested = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self._chats: list[dict[str, str]] = []
        self._current_id = ""
        self._presenter = False
        self._search = QLineEdit()
        self._search.setObjectName("search")
        self._search.setPlaceholderText(GUI_CHAT_SEARCH_PLACEHOLDER)
        self._search.textChanged.connect(self._render)
        self._list = QListWidget()
        self._list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self._list.setWordWrap(False)
        self._list.setHorizontalScrollMode(QListWidget.ScrollMode.ScrollPerPixel)
        self._list.viewport().installEventFilter(self)
        self._list.itemClicked.connect(self._clicked)
        self._list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self._list.customContextMenuRequested.connect(self._show_menu)
        margin = TOKENS.spacing.md
        layout = QVBoxLayout(self)
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(TOKENS.spacing.sm)
        layout.addWidget(self._search)
        layout.addWidget(self._list, 1)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self._list.viewport() and event.type() == QEvent.Type.Resize:
            self._fit_items()
        return super().eventFilter(watched, event)

    def _fit_items(self) -> None:
        """Every chat row is exactly as wide as the viewport; long titles elide."""
        width = self._list.viewport().width()
        height = self._list.fontMetrics().height() + ITEM_PAD
        for row in range(self._list.count()):
            item = self._list.item(row)
            if item.data(Qt.ItemDataRole.UserRole):
                item.setSizeHint(QSize(width, height))

    def set_chats(self, chats: list[dict[str, str]], current_id: str) -> None:
        self._chats = list(chats)
        self._current_id = current_id
        self._render()

    def chat_ids(self) -> list[str]:
        """Ids of the chats currently listed, top to bottom."""
        return [
            str(self._list.item(row).data(Qt.ItemDataRole.UserRole))
            for row in range(self._list.count())
            if self._list.item(row).data(Qt.ItemDataRole.UserRole)
        ]

    def group_labels(self) -> list[str]:
        return [
            self._list.itemWidget(self._list.item(row)).text()
            for row in range(self._list.count())
            if self._list.itemWidget(self._list.item(row)) is not None
        ]

    def title_of(self, session_id: str) -> str:
        for chat in self._chats:
            if chat["id"] == session_id:
                return str(chat.get("title") or NEW_CHAT_TITLE)
        return NEW_CHAT_TITLE

    def context_menu(self, session_id: str) -> QMenu:
        menu = GlassMenu(self)
        menu.addAction(
            GUI_RENAME_ACTION, lambda: self.rename_requested.emit(session_id)
        )
        menu.addAction(
            GUI_DELETE_ACTION, lambda: self.delete_requested.emit(session_id)
        )
        return menu

    def set_presenter(self, on: bool) -> None:
        """While presenting, only the open chat is listed (no personal titles)."""
        self._presenter = on
        self._render()

    def _render(self, *_args) -> None:
        self._list.clear()
        listed = self._chats
        if self._presenter:
            listed = [chat for chat in listed if chat["id"] == self._current_id]
        for label, chats in group_chats(listed, self._search.text()):
            self._add_header(label)
            for chat in chats:
                self._add_chat(chat)

    def _add_header(self, label: str) -> None:
        item = QListWidgetItem()
        item.setFlags(Qt.ItemFlag.NoItemFlags)
        heading = QLabel(label)
        heading.setObjectName("group-header")
        heading.ensurePolished()
        item.setSizeHint(QSize(0, heading.sizeHint().height() + ITEM_PAD))
        self._list.addItem(item)
        self._list.setItemWidget(item, heading)

    def _add_chat(self, chat: dict[str, str]) -> None:
        item = QListWidgetItem(str(chat.get("title") or NEW_CHAT_TITLE))
        item.setData(Qt.ItemDataRole.UserRole, chat["id"])
        item.setToolTip(item.text())
        item.setSizeHint(
            QSize(
                self._list.viewport().width(),
                self._list.fontMetrics().height() + ITEM_PAD,
            )
        )
        self._list.addItem(item)
        if chat["id"] == self._current_id:
            self._list.setCurrentItem(item)

    def _clicked(self, item: QListWidgetItem) -> None:
        session_id = item.data(Qt.ItemDataRole.UserRole)
        if session_id:
            self.opened.emit(str(session_id))

    def _show_menu(self, position: QPoint) -> None:
        item = self._list.itemAt(position)
        session_id = item.data(Qt.ItemDataRole.UserRole) if item else None
        if not session_id:
            return
        self.context_menu(str(session_id)).exec(
            self._list.viewport().mapToGlobal(position)
        )
