"""Texts of the in-chat grant card. The app is English-only."""

GRANT_TITLE = "The agent is asking for a one-time grant"
GRANT_TOOL_LABEL = "Tool"
GRANT_GOAL_LABEL = "Current goal"
GRANT_WHAT_LABEL = "What it is trying to do"
GRANT_NO_GOAL = "(no prompt text)"
GRANT_ALLOW = "Allow once"
GRANT_BLOCK = "Block"
GRANT_ALLOWED = "You allowed: {tool} \u00b7 {subject}"
GRANT_BLOCKED = "You blocked: {tool} \u00b7 {subject}"

_STORED_ALLOWED = "Ви дозволили"
_STORED_BLOCKED = "Ви заборонили"
_SHOWN_ALLOWED = "You allowed"
_SHOWN_BLOCKED = "You blocked"


def shown_system_line(text: str) -> str:
    """Show an old Ukrainian grant line with the English prefix. The tail stays."""
    if text.startswith(_STORED_ALLOWED):
        return _SHOWN_ALLOWED + text[len(_STORED_ALLOWED) :]
    if text.startswith(_STORED_BLOCKED):
        return _SHOWN_BLOCKED + text[len(_STORED_BLOCKED) :]
    return text
