"""Window behaviour for editing the open file: the baseline, the dot and Save."""

from __future__ import annotations

import weakref
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import shiboken6
from PySide6.QtCore import QTimer
from PySide6.QtGui import QKeySequence, QShortcut

from agent_project.consts import GUI_QUIT_NOT_SAVED
from agent_project.devices.backends.base import BackendError
from agent_project.files.diff import line_changes
from agent_project.files.save import (
    REFUSED_UNTRUSTED,
    REMOTE_POLL_MS,
    SAVE_OK,
    SAVE_REFUSED,
    FileStamp,
    OpenWatch,
    file_changes,
    path_moves,
    path_removals,
    save_file,
    take_stamp,
)
from agent_project.files.tree import KIND_DEVICE, KIND_LOCAL, FileTree, moved_path
from agent_project.files.viewer import (
    FILE_MARKDOWN,
    FILE_TEXT,
    MODE_EDITING,
    OpenFile,
)
from agent_project.gui.code_editor import buffer_text
from agent_project.gui.disk_watch import DiskWatch
from agent_project.gui.quit_dialog import (
    CHOICE_DISCARD,
    CHOICE_SAVE_ALL,
    QuitDialog,
)
from agent_project.gui.viewer_consts import (
    FILE_DELETED,
    SAVE_FAILED,
    SAVE_NO_BASELINE,
)
from agent_project.mounts import StorePathError, normalize_virtual_path


def _relay(window_ref: weakref.ref) -> Callable[[str], None]:
    """A listener for `file_changes()` that outlives nothing: it checks the window.

    It may be called from an agent thread; the signal hands the path to the GUI
    thread. A closed window is skipped.
    """

    def listener(virtual: str) -> None:
        window = window_ref()
        if window is None or not shiboken6.isValid(window):
            return
        try:
            window._file_changed.emit(virtual)
        except RuntimeError:
            return

    return listener


def _move_relay(window_ref: weakref.ref) -> Callable[[str, str], None]:
    """Hand `path_moved` to the window. A closed window is skipped."""

    def listener(old: str, new: str) -> None:
        window = window_ref()
        if window is None or not shiboken6.isValid(window):
            return
        try:
            window._path_moved.emit(old, new)
        except RuntimeError:
            return

    return listener


def _remove_relay(window_ref: weakref.ref) -> Callable[[str], None]:
    """Hand a tree delete to the window. A closed window is skipped."""

    def listener(virtual: str) -> None:
        window = window_ref()
        if window is None or not shiboken6.isValid(window):
            return
        try:
            window._path_removed.emit(virtual)
        except RuntimeError:
            return

    return listener


class FileEditing:
    """Mixin for AgenticWindow. The window owns `_viewer`, `_viewer_page`, `_toast`."""

    _file_watch: OpenWatch | None = None
    _pending_change: tuple[str, FileStamp] | None = None

    def _init_file_editing(self) -> None:
        """Cmd+S saves the open file; edits of the page mark it modified."""
        self._save_shortcut = QShortcut(
            QKeySequence(QKeySequence.StandardKey.Save), self
        )
        self._save_shortcut.activated.connect(self._save_open_file)
        self._viewer_page.modified_changed.connect(self._set_modified)
        self._watch_timer = QTimer(self)
        self._watch_timer.setInterval(REMOTE_POLL_MS)
        self._watch_timer.timeout.connect(self._poll_open_file)
        self._disk_watch = DiskWatch(self)
        file_changes().subscribe(_relay(weakref.ref(self)))
        path_moves().subscribe(_move_relay(weakref.ref(self)))
        path_removals().subscribe(_remove_relay(weakref.ref(self)))
        self._file_changed.connect(self._on_file_changed)
        self._path_moved.connect(self._on_path_moved)
        self._path_removed.connect(self._on_path_removed)
        bar = self._viewer_page.conflict_bar
        bar.keep_requested.connect(self._keep_my_edits)
        bar.load_requested.connect(self._load_agent_version)
        bar.diff_requested.connect(self._show_pending_diff)

    def _begin_file_session(self, virtual: str) -> None:
        """Take the baseline of the file that was just opened."""
        try:
            self._file_watch = OpenWatch(self._chat.store, virtual, self._hub_or_none())
        except (StorePathError, OSError, BackendError):
            self._file_watch = None
        self._pending_change = None
        self._watch_timer.start()
        self._follow_disk(virtual)

    def _end_file_session(self) -> None:
        self._watch_timer.stop()
        self._disk_watch.stop()
        self._file_watch = None
        self._pending_change = None

    def _follow_disk(self, virtual: str, *, quiet: bool = False) -> None:
        """A local file is watched on disk. A device file stays on the poll timer."""
        self._disk_watch.stop()
        try:
            location = FileTree(self._chat.store, self._hub_or_none()).locate(virtual)
        except StorePathError:
            return
        if location.kind != KIND_LOCAL or not location.host:
            return
        self._disk_watch.follow(virtual, Path(location.host), quiet=quiet)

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
            self._unsaved.update(opened.virtual, text, opened.mode)
            self._unsaved.note_saved(
                opened.virtual, result.stamp.digest, result.stamp.mtime_ns
            )
            self._refresh_unsaved_dock()
            return
        if result.status == SAVE_REFUSED and result.message == REFUSED_UNTRUSTED:
            self._popup_trust_menu(then_save=True)
            return
        self._toast.show_message(result.message or SAVE_FAILED)

    def _poll_open_file(self) -> None:
        """Local and remote alike: a change is announced once through file_changes."""
        if self._file_watch is not None:
            self._file_watch.poll()

    def _on_file_changed(self, virtual: str) -> None:
        """Someone else wrote the open file. Show it, or ask when edits are unsaved."""
        opened = self._viewer.open_file
        watch = self._file_watch
        if not self._viewer_shown or opened is None or watch is None:
            return
        if self._viewer_page.editor() is None:
            return
        try:
            if normalize_virtual_path(virtual) != opened.virtual:
                return
        except StorePathError:
            return
        if self._local_file_missing(opened.virtual):
            self._viewer_page.show_placeholder(FILE_DELETED)
            return
        outside = self._read_outside_version(opened)
        if outside is None:
            return
        text, stamp = outside
        if buffer_text(text) == self._viewer_page.text():
            watch.adopt(stamp)
            self._rebase_buffer(stamp)
            return
        if opened.modified:
            self._pending_change = (text, stamp)
            self._viewer_page.conflict_bar.show()
            return
        self._viewer_page.apply_text(text)
        watch.adopt(stamp)
        self._rebase_buffer(stamp)

    def _local_file_missing(self, virtual: str) -> bool:
        try:
            location = FileTree(self._chat.store, self._hub_or_none()).locate(virtual)
        except StorePathError:
            return False
        if location.kind != KIND_LOCAL or not location.host:
            return False
        return not Path(location.host).exists()

    def _read_outside_version(self, opened: OpenFile) -> tuple[str, FileStamp] | None:
        """The file as it is now and its stamp, or None when it cannot be shown."""
        try:
            stamp = take_stamp(self._chat.store, self._hub_or_none(), opened.virtual)
            fresh = self._viewer.open(opened.virtual)
        except (StorePathError, OSError, BackendError):
            return None
        text = self._viewer.text
        if fresh.kind not in (FILE_TEXT, FILE_MARKDOWN):
            self._viewer.open_file = opened
            return None
        self._viewer.open_file = replace(
            fresh, mode=opened.mode, modified=opened.modified
        )
        return text, stamp

    def _keep_my_edits(self) -> None:
        """The buffer stays as it is. A later save is allowed to replace the file."""
        pending, watch = self._pending_change, self._file_watch
        self._pending_change = None
        self._viewer_page.conflict_bar.close_bar()
        if pending is not None and watch is not None:
            watch.adopt(pending[1])
            self._adopt_buffer_stamp(pending[1])

    def _load_agent_version(self) -> None:
        """Take the agent's text. The old buffer stays on the editor's undo stack."""
        pending, watch = self._pending_change, self._file_watch
        self._pending_change = None
        self._viewer_page.conflict_bar.close_bar()
        if pending is None or watch is None:
            return
        self._viewer_page.apply_text(pending[0])
        watch.adopt(pending[1])
        self._rebase_buffer(pending[1])

    def _show_pending_diff(self) -> None:
        """List what the agent's version differs by. The buffer is not touched."""
        pending = self._pending_change
        buffer = self._viewer_page.text()
        if pending is None or buffer is None:
            return
        self._viewer_page.conflict_bar.show_diff(
            line_changes(buffer, buffer_text(pending[0]))
        )

    # ---- unsaved buffers --------------------------------------------------

    def _restore_buffer(self, opened: OpenFile) -> tuple[OpenFile, str]:
        """An edited file comes back as the user left it, not as the disk has it."""
        buffer = self._unsaved.get(opened.virtual)
        if (
            buffer is None
            or not buffer.modified
            or opened.kind not in (FILE_TEXT, FILE_MARKDOWN)
        ):
            return opened, self._viewer.text
        self._viewer.set_mode(buffer.mode)
        restored = self._viewer.open_file
        return (opened if restored is None else restored), buffer.current

    def _bind_buffer(self, opened: OpenFile) -> None:
        """Start (or resume) remembering the file that was just put on show."""
        editor = self._viewer_page.editor()
        watch = self._file_watch
        if editor is None or watch is None:
            self._refresh_unsaved_dock()
            return
        buffer = self._unsaved.get(opened.virtual)
        if buffer is not None and buffer.modified:
            watch.adopt(self._unsaved.stamp_of(opened.virtual))
            editor.document().setModified(True)
        elif buffer is None:
            stamp = watch.stamp
            self._unsaved.remember(
                opened.virtual,
                editor.toPlainText(),
                stamp.digest,
                stamp.mtime_ns,
                opened.mode,
                stamp.bom,
                stamp.newline,
            )
        else:
            buffer.loaded = buffer.current = editor.toPlainText()
            self._adopt_buffer_stamp(watch.stamp)
        editor.textChanged.connect(self._sync_buffer)
        self._refresh_unsaved_dock()

    def _sync_buffer(self) -> None:
        """Every edit lands in the registry, so it survives leaving the file."""
        opened = self._viewer.open_file
        text = self._viewer_page.text()
        if not self._viewer_shown or opened is None or text is None:
            return
        if self._unsaved.get(opened.virtual) is None:
            return
        self._unsaved.update(opened.virtual, text, opened.mode)
        self._refresh_unsaved_dock()

    def _adopt_buffer_stamp(self, stamp: FileStamp) -> None:
        """The disk version the next save is checked against."""
        buffer = self._unsaved.get(stamp.virtual)
        if buffer is None:
            return
        buffer.digest = stamp.digest
        buffer.mtime_ns = stamp.mtime_ns
        buffer.bom = stamp.bom
        buffer.newline = stamp.newline

    def _rebase_buffer(self, stamp: FileStamp) -> None:
        """The editor now shows what is on disk: the buffer is clean again."""
        opened = self._viewer.open_file
        text = self._viewer_page.text()
        if opened is None or text is None:
            return
        if self._unsaved.get(opened.virtual) is None:
            return
        self._unsaved.update(opened.virtual, text, opened.mode)
        self._unsaved.note_saved(opened.virtual, stamp.digest, stamp.mtime_ns)
        self._adopt_buffer_stamp(stamp)
        self._refresh_unsaved_dock()

    def _reorder_unsaved(self, virtuals: list[str]) -> None:
        self._unsaved.reorder(virtuals)
        self._refresh_unsaved_dock()

    def _refresh_unsaved_dock(self) -> None:
        """The dock lists unsaved files other than the one on screen.

        A deleted file with edits stays listed, even while its placeholder is open.
        """
        opened = self._viewer.open_file if self._viewer_shown else None
        shown = opened.virtual if opened is not None else ""
        files = [
            item
            for item in self._unsaved.unsaved()
            if item != shown or self._unsaved.is_deleted(item)
        ]
        deleted = {item for item in files if self._unsaved.is_deleted(item)}
        self._unsaved_dock.set_files(files, deleted)
        self._shell.set_right_open(bool(files))
        self._backdrop.touch()

    def _on_path_moved(self, old: str, new: str) -> None:
        """A rename or move. Buffers, the open label, and exact trusts follow."""
        self._unsaved.retarget(old, new)
        self._viewer.trust.save(self._chat.settings)
        self._files_panel.note_move(old, new)
        opened = self._viewer.open_file
        if opened is not None:
            updated = moved_path(opened.virtual, old, new)
            if updated is not None:
                self._retarget_open(opened, updated)
        self._refresh_unsaved_dock()

    def _on_path_removed(self, virtual: str) -> None:
        """A tree delete. Unsaved edits stay in the dock, marked deleted."""
        opened = self._viewer.open_file
        self._unsaved.mark_deleted(virtual)
        hit = opened is not None and moved_path(opened.virtual, virtual, virtual)
        if hit and self._unsaved.is_deleted(opened.virtual):
            self._disk_watch.stop()
            self._viewer_page.show_placeholder(FILE_DELETED)
            self._refresh_unsaved_dock()
            return
        if hit:
            self._close_viewer()
            self._toast.show_message(FILE_DELETED)
            return
        self._refresh_unsaved_dock()

    def _retarget_open(self, opened: OpenFile, updated: str) -> None:
        name = updated.rsplit("/", 1)[-1] or updated
        real, device_id = self._real_of(updated, opened)
        fresh = replace(
            opened, virtual=updated, real=real, name=name, device_id=device_id
        )
        self._viewer.open_file = fresh
        self._viewer_page.note_path(fresh)
        if self._viewer_shown:
            self._topbar.show_file(
                name,
                fresh.mode == MODE_EDITING,
                self._viewer.trust.is_trusted(updated),
            )
            self._topbar.model_pill.set_file_modified(fresh.modified)
        watch = self._file_watch
        if watch is not None:
            watch.virtual = updated
            watch.stamp = replace(watch.stamp, virtual=updated)
        self._follow_disk(updated, quiet=True)

    def _real_of(self, virtual: str, opened: OpenFile) -> tuple[str, str]:
        try:
            location = FileTree(self._chat.store, self._hub_or_none()).locate(virtual)
        except StorePathError:
            return opened.real, opened.device_id
        if location.kind == KIND_DEVICE:
            return f"{location.device_id}:{location.companion}", location.device_id
        return location.host, ""

    # ---- quitting ----------------------------------------------------------

    def _confirm_quit(self) -> bool:
        """True when the window may close. Unsaved files are asked about first."""
        pending = self._unsaved.unsaved()
        if not pending:
            return True
        dialog = QuitDialog(
            [item.rsplit("/", 1)[-1] for item in pending],
            self,
            self._chat.settings.translucency,
        )
        dialog.exec()
        if dialog.choice == CHOICE_DISCARD:
            for virtual in pending:
                self._unsaved.revert(virtual)
            return True
        return dialog.choice == CHOICE_SAVE_ALL and self._save_all_unsaved()

    def _save_all_unsaved(self) -> bool:
        """Save every unsaved file. The first one that cannot be saved stops it."""
        for virtual in self._unsaved.unsaved():
            buffer = self._unsaved.get(virtual)
            if buffer is None:
                continue
            reason = ""
            try:
                result = save_file(
                    self._chat.store,
                    self._hub_or_none(),
                    self._viewer.trust,
                    virtual,
                    buffer.current,
                    self._unsaved.stamp_of(virtual),
                )
            except (StorePathError, OSError, BackendError) as error:
                result, reason = None, str(error)
            if result is not None and result.status == SAVE_OK and result.stamp:
                self._unsaved.note_saved(
                    virtual, result.stamp.digest, result.stamp.mtime_ns
                )
                self._mark_saved_on_screen(result.stamp)
                continue
            reason = reason or (result.message if result else "") or SAVE_FAILED
            self._toast.show_message(
                GUI_QUIT_NOT_SAVED.format(
                    name=virtual.rsplit("/", 1)[-1], reason=reason
                )
            )
            return False
        return True

    def _mark_saved_on_screen(self, stamp: FileStamp) -> None:
        opened = self._viewer.open_file
        if not self._viewer_shown or opened is None or opened.virtual != stamp.virtual:
            return
        if self._file_watch is not None:
            self._file_watch.adopt(stamp)
        self._viewer_page.mark_clean()
