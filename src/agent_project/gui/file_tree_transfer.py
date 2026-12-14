"""Move or copy a tree item to another folder, with progress for slow transfers."""

from __future__ import annotations

import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import TYPE_CHECKING

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QProgressBar,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from agent_project.consts import DELETE_PERMANENT
from agent_project.files.ops import (
    CANCELLED_MESSAGE,
    OP_CANCELLED,
    OP_ERROR,
    OP_OK,
    FileOps,
    OpResult,
)
from agent_project.files.tree import KIND_LOCAL, FileTree
from agent_project.gui.file_tree_consts import (
    DIALOG_WIDTH,
    FAILED_MESSAGE,
    LABEL_CANCEL,
    TEXT_CANCELLING,
    TEXT_COPYING,
    TEXT_KEPT_ORIGINAL,
    TITLE_TRANSFER,
    TRANSFER_LARGE_BYTES,
    TRANSFER_SCAN_LIMIT,
)
from agent_project.gui.file_tree_menu import in_trash, root_of
from agent_project.gui.file_tree_runner import OpCall, OpRunner
from agent_project.gui.file_tree_trash import trust_trash
from agent_project.gui.glass_dialog import GlassDialog
from agent_project.mounts import StorePathError

if TYPE_CHECKING:
    from agent_project.gui.file_tree_actions import TreeServices
    from agent_project.gui.file_tree_panel import FileTreePanel

DEVICE_HEAD = "/device/"
Executor = Callable[[OpCall, str], OpResult]


class _Done(QObject):
    """Carries `finished` from the worker thread to the GUI thread."""

    finished = Signal()


class ProgressDialog(GlassDialog):
    """An endless bar and a Cancel that waits for the running copy to end."""

    def __init__(
        self, parent: QWidget | None, text: str, cancel: threading.Event
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle(TITLE_TRANSFER)
        self.setModal(True)
        self.setMinimumWidth(DIALOG_WIDTH)
        self._cancel = cancel
        self.label = QLabel(text)
        self.label.setWordWrap(True)
        bar = QProgressBar()
        bar.setRange(0, 0)
        bar.setTextVisible(False)
        self.cancel_button = QPushButton(LABEL_CANCEL)
        self.cancel_button.clicked.connect(self.reject)
        row = QHBoxLayout()
        row.addStretch(1)
        row.addWidget(self.cancel_button)
        layout = QVBoxLayout(self)
        layout.addWidget(self.label)
        layout.addWidget(bar)
        layout.addLayout(row)

    def reject(self) -> None:
        """Cancel never closes the box mid-copy; it only stops the delete step."""
        self._cancel.set()
        self.label.setText(TEXT_CANCELLING)
        self.cancel_button.setEnabled(False)


def run_with_progress(
    parent: QWidget | None,
    text: str,
    work: Callable[[], OpResult],
    cancel: threading.Event,
) -> OpResult:
    """Run `work` on a thread behind a progress box. Returns when it is done."""
    outcome: list[OpResult] = []
    done = _Done()
    dialog = ProgressDialog(parent, text, cancel)

    def target() -> None:
        try:
            outcome.append(work())
        except Exception as error:  # noqa: BLE001 - shown to the user, not raised
            outcome.append(OpResult(OP_ERROR, str(error) or FAILED_MESSAGE))
        done.finished.emit()

    done.finished.connect(dialog.accept, Qt.ConnectionType.QueuedConnection)
    thread = threading.Thread(target=target, daemon=True)
    thread.start()
    try:
        dialog.exec()
        thread.join()
    finally:
        dialog.deleteLater()
        done.deleteLater()
    return outcome[0]


class TreeTransfer:
    """Same root: move. Another root: copy, then delete the original."""

    def __init__(
        self, panel: FileTreePanel, services: TreeServices, runner: OpRunner
    ) -> None:
        self._panel = panel
        self._services = services
        self._runner = runner

    def run(self, source: str, target: str, *, copy: bool) -> OpResult:
        """Bring `source` into the folder `target`. Failures reach the notice.

        Dropping on Trash always trashes; `copy` is ignored there.
        """
        ops = self._services.ops_source()
        roots = self._panel.tree().list_roots()
        same_root = root_of(roots, source) == root_of(roots, target)
        cancel = threading.Event()
        name = source.rsplit("/", 1)[-1]

        def execute(step: OpCall, choice: str) -> OpResult:
            if not self._needs_progress(source, target):
                return step(choice)
            return run_with_progress(
                self._panel,
                TEXT_COPYING.format(name=name),
                lambda: step(choice),
                cancel,
            )

        if in_trash(target):
            result = self._runner.run(
                lambda _choice: ops.trash(source, cancel.is_set), execute=execute
            )
        elif same_root and not copy:
            result = self._runner.run(
                lambda choice: ops.move(source, target, choice), execute=execute
            )
        else:
            result = self._copy_then_delete(ops, source, target, copy, execute, cancel)
        self._finish(result, target)
        return result

    def _copy_then_delete(
        self,
        ops: FileOps,
        source: str,
        target: str,
        copy_only: bool,
        execute: Executor,
        cancel: threading.Event,
    ) -> OpResult:
        copied = self._runner.run(
            lambda choice: ops.copy(source, target, choice), execute=execute
        )
        if copied.status != OP_OK or copy_only:
            return copied
        if cancel.is_set():
            return OpResult(OP_CANCELLED, TEXT_KEPT_ORIGINAL, source)
        removed = self._runner.run(lambda _choice: ops.delete(source))
        if removed.status in (OP_OK, DELETE_PERMANENT):
            return copied
        return removed

    def _finish(self, result: OpResult, target: str) -> None:
        if result.status == OP_OK:
            if in_trash(target):
                trust_trash(self._services)
                return
            self._select(result.path, target)
            return
        if result.status == OP_CANCELLED and result.message == CANCELLED_MESSAGE:
            return
        self._services.notice(result.message or FAILED_MESSAGE)

    def _select(self, virtual: str, target: str) -> None:
        folder = self._panel.node(target)
        if folder is not None:
            self._panel.expand(folder, animated=False)
        node = self._panel.node(virtual)
        if node is not None:
            self._panel.select(node)

    def _needs_progress(self, source: str, target: str) -> bool:
        if source.startswith(DEVICE_HEAD) or target.startswith(DEVICE_HEAD):
            return True
        return _is_large(self._panel.tree(), source)


def _is_large(tree: FileTree, virtual: str) -> bool:
    try:
        where = tree.locate(virtual)
    except StorePathError:
        return False
    if where.kind != KIND_LOCAL:
        return False
    total = 0
    seen = 0
    for path in _walk(Path(where.host)):
        seen += 1
        total += _size(path)
        if total > TRANSFER_LARGE_BYTES or seen > TRANSFER_SCAN_LIMIT:
            return True
    return False


def _walk(path: Path) -> Iterator[Path]:
    if not path.is_dir():
        yield path
        return
    yield from path.rglob("*")


def _size(path: Path) -> int:
    try:
        return path.stat().st_size if path.is_file() else 0
    except OSError:
        return 0
