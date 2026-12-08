"""One function decides what a device action needs: nothing, a question, or no."""

from __future__ import annotations

from agent_project.devices.constants import (
    CLASS_FORGET,
    CLASS_NOTIFY,
    CLASS_PAIR,
    CLASS_READ,
    LEVEL_ASK,
    LEVEL_FULL,
    LEVEL_OFF,
    LEVEL_TRUSTED,
    VERDICT_ALLOW,
    VERDICT_ASK,
    VERDICT_DENY,
)

ALWAYS_ASK = frozenset({CLASS_FORGET, CLASS_PAIR})
TRUSTED_AUTO = frozenset({CLASS_READ, CLASS_NOTIFY})


def decide(level: str, trusted: bool, action_class: str) -> str:
    """allow, ask or deny for one device action at the owner's permission level."""
    if level == LEVEL_OFF:
        return VERDICT_DENY
    if action_class == CLASS_READ:
        return VERDICT_ALLOW
    if action_class in ALWAYS_ASK:
        return VERDICT_ASK
    if level == LEVEL_FULL:
        return VERDICT_ALLOW
    if level == LEVEL_TRUSTED and trusted and action_class in TRUSTED_AUTO:
        return VERDICT_ALLOW
    if level in (LEVEL_ASK, LEVEL_TRUSTED):
        return VERDICT_ASK
    return VERDICT_DENY
