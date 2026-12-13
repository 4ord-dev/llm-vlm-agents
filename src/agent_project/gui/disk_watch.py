"""Watch one local file and the folder around it.

An atomic replace removes the file from the watcher. The folder watch stays,
and the file is added again on the next event.
"""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QObject, QTimer

from agent_project.files.save import CHANGE_DEBOUNCE_MS, emit_file_changed


class DiskWatch(QObject):
    """Debounce disk events, then announce the virtual path on the file bus."""

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._virtual = ""
        self._host: Path | None = None
        self._watcher = QFileSystemWatcher(self)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(CHANGE_DEBOUNCE_MS)
        self._quiet = False
        self._timer.timeout.connect(self._announce)
        self._watcher.fileChanged.connect(self._kick)
        self._watcher.directoryChanged.connect(self._kick)

    def follow(self, virtual: str, host: Path, *, quiet: bool = False) -> None:
        """Watch this file. A previous file is dropped first.

        `quiet` swallows the directory event a rename just caused, so that
        move is not announced as a content change.
        """
        self.stop()
        self._virtual = virtual
        self._host = host
        self._quiet = quiet
        self._arm()
        if quiet:
            self._timer.start()

    def stop(self) -> None:
        self._timer.stop()
        self._quiet = False
        self._virtual = ""
        self._host = None
        self._watcher.removePaths(self._watcher.files())
        self._watcher.removePaths(self._watcher.directories())

    def files(self) -> list[str]:
        return list(self._watcher.files())

    def directories(self) -> list[str]:
        return list(self._watcher.directories())

    def poke_file(self, path: str) -> None:
        """The same signal the watcher emits when the file changes."""
        self._watcher.fileChanged.emit(path)

    def poke_directory(self, path: str) -> None:
        """The same signal the watcher emits when the folder changes."""
        self._watcher.directoryChanged.emit(path)

    def flush(self) -> None:
        """Run a pending announcement now. Tests use this instead of sleeping."""
        if self._timer.isActive():
            self._timer.stop()
            self._announce()

    def _kick(self, _path: str) -> None:
        self._arm()
        self._timer.start()

    def _arm(self) -> None:
        host = self._host
        if host is None:
            return
        folder = str(host.parent)
        if folder not in self._watcher.directories():
            self._watcher.addPath(folder)
        file_path = str(host)
        if host.is_file() and file_path not in self._watcher.files():
            self._watcher.addPath(file_path)

    def _announce(self) -> None:
        if self._quiet:
            self._quiet = False
            self._arm()
            return
        if self._virtual:
            emit_file_changed(self._virtual)
