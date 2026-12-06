"""Python-side grants for sensitive tools. The model cannot grant itself."""

from collections.abc import Callable

from agent_project.consts import (
    CONFIRM_BLOCK_MESSAGE,
    STATUS_CONFIRMATION_REQUIRED,
    TOOL_ACTIONS,
)
from agent_project.results import ToolObservation, observation


class ConfirmationGate:
    """Remember which sensitive actions the owner actually allowed."""

    def __init__(self) -> None:
        self._grants: set[tuple[str, str]] = set()

    def is_granted(self, action: str, virtual_path: str) -> bool:
        return (action, virtual_path) in self._grants

    def grant(self, action: str, virtual_path: str) -> None:
        self._grants.add((action, virtual_path))

    def deny(self, action: str, virtual_path: str) -> None:
        self._grants.discard((action, virtual_path))


def run_gated(
    tool: str,
    subject: str,
    gate: ConfirmationGate,
    run: Callable[[], ToolObservation],
) -> ToolObservation:
    """Run `run` only with an owner grant for (tool's action, subject); use it once."""
    action = TOOL_ACTIONS[tool]
    if not gate.is_granted(action, subject):
        return observation(
            STATUS_CONFIRMATION_REQUIRED,
            CONFIRM_BLOCK_MESSAGE.format(tool=tool),
            confirm_subject=subject,
        )
    result = run()
    gate.deny(action, subject)
    return result
