"""Window behaviour for editing the open file: the baseline, the dot and Save."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtGui import QKeySequence, QShortcut

from agent_project.devices.backends.base import BackendError
from agent_project.files.save import (
    REFUSED_UNTRUSTED,
    SAVE_OK,
    SAVE_REFUSED,
    OpenWatch,
    save_file,
)
from agent_project.gui.viewer_consts import SAVE_FAILED, SAVE_NO_BASELINE
from agent_project.mounts import StorePathError


class FileEditing:
    """Mixin for AgenticWindow. The window owns `_viewer`, `_viewer_page`, `_toast`."""

    _file_watch: OpenWatch | None = None

    def _init_file_editing(self) -> None:
        """Cmd+S saves the open file; edits of the page mark it modified."""
        self._save_shortcut = QShortcut(
            QKeySequence(QKeySequence.StandardKey.Save), self
        )
        self._save_shortcut.activated.connect(self._save_open_file)
        self._viewer_page.modified_changed.connect(self._set_modified)

    def _begin_file_session(self, virtual: str) -> None:
        """Take the baseline of the file that was just opened."""
        try:
            self._file_watch = OpenWatch(self._chat.store, virtual, self._hub_or_none())
        except (StorePathError, OSError, BackendError):
            self._file_watch = None

    def _end_file_session(self) -> None:
        self._file_watch = None

    def _set_modified(self, modified: bool) -> None:
        opened = self._viewer.open_file
        if opened is None or opened.modified == modified:
            return
        self._viewer.open_file = replace(opened, modified=modified)
        self._topbar.model_pill.set_file_modified(modified)

    def _save_open_file(self) -> None:
        """Save the buffer. An untrusted file asks for trust first, then saves."""
        opened = self._viewer.open_file
        text = self._viewer_page.text()
        if not self._viewer_shown or opened is None or text is None:
            return
        if not self._viewer.trust.is_trusted(opened.virtual):
            self._popup_trust_menu(then_save=True)
            return
        if not opened.modified:
            return
        watch = self._file_watch
        if watch is None:
            self._toast.show_message(SAVE_NO_BASELINE)
            return
        result = save_file(
            self._chat.store,
            self._hub_or_none(),
            self._viewer.trust,
            opened.virtual,
            text,
            watch.stamp,
        )
        if result.status == SAVE_OK and result.stamp is not None:
            watch.adopt(result.stamp)
            self._viewer_page.mark_clean()
            return
        if result.status == SAVE_REFUSED and result.message == REFUSED_UNTRUSTED:
            self._popup_trust_menu(then_save=True)
            return
        self._toast.show_message(result.message or SAVE_FAILED)
