"""The one path every hardware tool takes: permission level, owner question, run."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
)
from agent_project.devices.constants import (
    CLASS_READ,
    DENIED_BY_LEVEL,
    VERDICT_ALLOW,
    VERDICT_ASK,
    VERDICT_DENY,
)
from agent_project.devices.policy import decide
from agent_project.policy import PolicyState, injection_text
from agent_project.results import ToolObservation, observation


@dataclass(frozen=True)
class GatedCall:
    """What the policy needs to know about one tool call."""

    tool: str
    action: str | None
    subject: str
    action_class: str
    trusted: bool
    level: str


def _verdict(call: GatedCall, checks: PolicyState) -> str:
    verdict = decide(call.level, call.trusted, call.action_class)
    tainted = checks.taint_guard and checks.tainted_by is not None
    if verdict == VERDICT_ALLOW and call.action_class != CLASS_READ and tainted:
        return VERDICT_ASK
    return verdict


def _scan(result: ToolObservation, checks: PolicyState) -> None:
    """Text that came from hardware may carry an injected instruction."""
    marker = injection_text(result.text)
    if marker is not None:
        checks.taint(marker)


def _with_auto(result: ToolObservation, level: str, subject: str) -> ToolObservation:
    return ToolObservation(
        text=result.text,
        status=result.status,
        confirm_subject=subject,
        auto_policy=level,
    )


def run_gated(
    call: GatedCall,
    gate: ConfirmationGate,
    checks: PolicyState,
    run: Callable[[], ToolObservation],
) -> ToolObservation:
    """Deny, ask or run `call` at the owner's level; ask means single-use grant."""
    verdict = _verdict(call, checks)
    if verdict == VERDICT_DENY:
        return observation(
            STATUS_DENIED, DENIED_BY_LEVEL.format(level=call.level, tool=call.tool)
        )
    asks = verdict == VERDICT_ASK
    if asks and not gate.is_granted(call.action, call.subject):
        return observation(
            STATUS_CONFIRMATION_REQUIRED,
            f"Python blocked {call.tool} until the owner confirms.",
            confirm_subject=call.subject,
        )
    result = run()
    if asks:
        gate.deny(call.action, call.subject)
    _scan(result, checks)
    if verdict == VERDICT_ALLOW and call.action_class != CLASS_READ:
        return _with_auto(result, call.level, call.subject)
    return result
