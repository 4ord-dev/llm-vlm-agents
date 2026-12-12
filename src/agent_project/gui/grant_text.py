"""Texts of the in-chat grant card and its system line, per language.

AppSettings has no language field, so the line uses `GRANT_LANGUAGE`.
"""

GRANT_LANGUAGE = "uk"

GRANT_TITLE = "The agent is asking for a one-time grant"
GRANT_TOOL_LABEL = "Tool"
GRANT_GOAL_LABEL = "Current goal"
GRANT_WHAT_LABEL = "What it is trying to do"
GRANT_NO_GOAL = "(no prompt text)"
GRANT_ALLOW = "Allow once"
GRANT_BLOCK = "Block"

GRANT_ALLOWED_LINE = {
    "uk": "Ви дозволили: {tool} \u00b7 {subject}",
    "en": "You allowed: {tool} \u00b7 {subject}",
    "pl": "Zezwoliłeś: {tool} \u00b7 {subject}",
}
GRANT_BLOCKED_LINE = {
    "uk": "Ви заборонили: {tool} \u00b7 {subject}",
    "en": "You blocked: {tool} \u00b7 {subject}",
    "pl": "Zablokowałeś: {tool} \u00b7 {subject}",
}
