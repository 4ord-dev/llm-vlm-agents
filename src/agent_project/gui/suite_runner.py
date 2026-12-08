"""Run one evaluation command in a child process and stream its output."""

from __future__ import annotations

import re
from pathlib import Path

from PySide6.QtCore import QObject, QProcess, QTimer, Signal

from agent_project.consts import MILESTONE_PROGRESS_PATTERN, MILESTONE_TERMINATE_MS

_PROGRESS = re.compile(MILESTONE_PROGRESS_PATTERN)


class SuiteRunner(QObject):
    """A QProcess with line-by-line output, a progress percentage and Cancel."""

    line = Signal(str)
    progress = Signal(int)
    finished = Signal(int, bool)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._process = QProcess(self)
        self._process.setProcessChannelMode(QProcess.ProcessChannelMode.MergedChannels)
        self._process.readyReadStandardOutput.connect(self._read)
        self._process.finished.connect(self._done)
        self._buffer = ""
        self._cancelled = False

    def running(self) -> bool:
        return self._process.state() != QProcess.ProcessState.NotRunning

    def start(self, program: str, args: list[str], cwd: Path) -> None:
        self._buffer = ""
        self._cancelled = False
        self._process.setWorkingDirectory(str(cwd))
        self._process.start(program, args)

    def cancel(self) -> None:
        """Ask the process to stop, and kill it if it does not."""
        if not self.running():
            return
        self._cancelled = True
        self._process.terminate()
        QTimer.singleShot(MILESTONE_TERMINATE_MS, self._process.kill)

    def _read(self) -> None:
        text = bytes(self._process.readAllStandardOutput().data()).decode(
            "utf-8", errors="replace"
        )
        *lines, self._buffer = (self._buffer + text).split("\n")
        for item in lines:
            self._emit(item)

    def _emit(self, text: str) -> None:
        self.line.emit(text)
        found = _PROGRESS.search(text)
        if found:
            self.progress.emit(int(found.group(1)))

    def _done(self, exit_code: int, _status: QProcess.ExitStatus) -> None:
        self._read()
        if self._buffer:
            self._emit(self._buffer)
            self._buffer = ""
        self.finished.emit(exit_code, self._cancelled)
