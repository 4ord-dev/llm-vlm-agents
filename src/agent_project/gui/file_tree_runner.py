"""Run one FileOps call and answer what it asks: trust first, then a taken name."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtWidgets import QWidget

from agent_project.files.ops import (
    CANCELLED_MESSAGE,
    CHOICE_CANCEL,
    OP_CANCELLED,
    OP_EXISTS,
    OP_TRUST,
    OpResult,
)
from agent_project.files.tree import parent_virtual
from agent_project.files.viewer import TrustStore
from agent_project.gui import file_tree_dialogs as dialogs
from agent_project.gui.file_tree_consts import CHOICE_FILE, CHOICE_PATH

OpCall = Callable[[str], OpResult]


class OpRunner:
    """Turns `trust_required` and `exists` into the user's choice, once each."""

    def __init__(
        self,
        parent: QWidget,
        trust_source: Callable[[], TrustStore],
        on_trusted: Callable[[], None],
        is_folder: Callable[[str], bool],
    ) -> None:
        self._parent = parent
        self._trust_source = trust_source
        self._on_trusted = on_trusted
        self._is_folder = is_folder

    def run(
        self,
        call: OpCall,
        *,
        execute: Callable[[OpCall, str], OpResult] | None = None,
    ) -> OpResult:
        """Call with no choice, again after trust, and again after a name choice.

        `execute` runs one call; it lets the caller show progress. A cancelled
        question returns OP_CANCELLED and nothing is written.
        """
        invoke = execute or (lambda step, choice: step(choice))
        result = invoke(call, "")
        if result.status == OP_TRUST:
            if not self._ask_trust(result):
                return OpResult(OP_CANCELLED, CANCELLED_MESSAGE, result.path)
            result = invoke(call, "")
        if result.status != OP_EXISTS:
            return result
        choice = dialogs.ask_conflict(self._parent, _name(result.path))
        if choice == CHOICE_CANCEL:
            return OpResult(OP_CANCELLED, CANCELLED_MESSAGE, result.path)
        return invoke(call, choice)

    def _ask_trust(self, result: OpResult) -> bool:
        paths = result.paths or (result.path,)
        folder = self._folder_for(paths)
        choice = dialogs.ask_trust(self._parent, _name(paths[0]), folder)
        trust = self._trust_source()
        if choice == CHOICE_FILE:
            for path in paths:
                trust.trust_file(path)
        elif choice == CHOICE_PATH:
            trust.trust_path(folder)
        else:
            return False
        self._on_trusted()
        return True

    def _folder_for(self, paths: tuple[str, ...]) -> str:
        for path in paths:
            if self._is_folder(path):
                return path
        return parent_virtual(paths[0])


def _name(virtual: str) -> str:
    return virtual.rsplit("/", 1)[-1] or virtual
