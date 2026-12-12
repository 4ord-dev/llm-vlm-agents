"""Export a chat as Markdown or JSON. Only virtual paths ever leave the app."""

from __future__ import annotations

import json
from typing import Any

from agent_project.consts import (
    EXPORT_AGENT_HEADING,
    EXPORT_ATTACHMENTS_LABEL,
    EXPORT_JSON_INDENT,
    EXPORT_SOURCES_LABEL,
    EXPORT_YOU_HEADING,
    NEW_CHAT_TITLE,
)


def _attachment_paths(raw: object) -> list[str]:
    """Virtual paths of a turn's attachments. Host paths are dropped."""
    if not isinstance(raw, list):
        return []
    paths: list[str] = []
    for entry in raw:
        virtual = entry if isinstance(entry, str) else (entry or {}).get("virtual")
        if virtual:
            paths.append(str(virtual))
    return paths


def _strings(raw: object) -> list[str]:
    return [str(item) for item in raw] if isinstance(raw, list) else []


def exported_turns(session: dict[str, Any]) -> list[dict[str, Any]]:
    """Turns reduced to goal, answer, cited and attachment virtual paths."""
    turns: list[dict[str, Any]] = []
    for turn in session.get("turns") or []:
        if not isinstance(turn, dict):
            continue
        goal = str(turn.get("goal") or "")
        entry = {
            "answer": str(turn.get("answer") or ""),
            "attachments": _attachment_paths(turn.get("attachments")),
            "cited": _strings(turn.get("cited")),
        }
        if goal.strip():
            entry = {"goal": goal, **entry}
        turns.append(entry)
    return turns


def export_json(session: dict[str, Any]) -> str:
    payload = {
        "title": str(session.get("title") or NEW_CHAT_TITLE),
        "turns": exported_turns(session),
    }
    return json.dumps(payload, indent=EXPORT_JSON_INDENT, ensure_ascii=False) + "\n"


def export_markdown(session: dict[str, Any]) -> str:
    lines = [f"# {session.get('title') or NEW_CHAT_TITLE}", ""]
    for turn in exported_turns(session):
        lines += [f"## {EXPORT_YOU_HEADING}", ""]
        if "goal" in turn:
            lines += [turn["goal"], ""]
        if turn["attachments"]:
            names = ", ".join(f"`{path}`" for path in turn["attachments"])
            lines += [f"{EXPORT_ATTACHMENTS_LABEL}: {names}", ""]
        lines += [f"## {EXPORT_AGENT_HEADING}", "", turn["answer"], ""]
        if turn["cited"]:
            names = ", ".join(f"`{path}`" for path in turn["cited"])
            lines += [f"{EXPORT_SOURCES_LABEL}: {names}", ""]
    return "\n".join(lines)
