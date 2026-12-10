"""Cache agent chats. Image bytes are not stored."""

import json
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import uuid4

from agent_project.agent import unwrap_goal
from agent_project.consts import (
    ATTACHMENTS_CHAT_TITLE,
    DRAFT_ATTACHMENTS_KEY,
    DRAFT_TEXT_KEY,
    NEW_CHAT_TITLE,
    NS_PER_SECOND,
    SESSION_DRAFT_KEY,
    SESSION_FILE_NAME,
    SESSION_ID_CHARS,
    SESSION_TITLE_MAX_CHARS,
    SESSIONS_DIR_NAME,
    TRACES_DIR_NAME,
)

_IMAGE_PLACEHOLDER = "[image]"
_LEGACY_MARK = ".migrated"
_last_now_ns = 0


def session_path(root: Path | None = None) -> Path:
    base = root if root is not None else Path.cwd()
    return base / TRACES_DIR_NAME / SESSION_FILE_NAME


def sessions_dir(root: Path | None = None) -> Path:
    base = root if root is not None else Path.cwd()
    return base / TRACES_DIR_NAME / SESSIONS_DIR_NAME


def new_session_id() -> str:
    return uuid4().hex[:SESSION_ID_CHARS]


def empty_session(session_id: str | None = None) -> dict[str, Any]:
    return {
        "id": session_id or new_session_id(),
        "title": NEW_CHAT_TITLE,
        "title_locked": False,
        "updated_at": _now(),
        "messages": [],
        "turns": [],
        SESSION_DRAFT_KEY: clean_draft(None),
    }


def clean_draft(raw: Any) -> dict[str, Any]:
    """A well-formed composer draft: text plus attachment paths, nothing else."""
    source = raw if isinstance(raw, dict) else {}
    attachments = source.get(DRAFT_ATTACHMENTS_KEY)
    return {
        DRAFT_TEXT_KEY: str(source.get(DRAFT_TEXT_KEY) or ""),
        DRAFT_ATTACHMENTS_KEY: [
            str(item) for item in attachments if isinstance(item, str)
        ]
        if isinstance(attachments, list)
        else [],
    }


def draft_is_empty(draft: dict[str, Any]) -> bool:
    return not draft[DRAFT_TEXT_KEY].strip() and not draft[DRAFT_ATTACHMENTS_KEY]


def _short_title(goal: str) -> str:
    if len(goal) > SESSION_TITLE_MAX_CHARS:
        return goal[: SESSION_TITLE_MAX_CHARS - 1] + "…"
    return goal


def _listed_title(loaded: dict[str, Any], turns: list[Any]) -> str:
    """An owner-chosen title stays; otherwise it follows the chat content."""
    stored = str(loaded.get("title") or "")
    if loaded.get("title_locked") and stored:
        return stored
    derived = title_from_turns(turns, list(loaded.get("messages") or []))
    if derived == NEW_CHAT_TITLE and stored:
        return stored
    return derived


def _has_user_message(messages: list[Any] | None) -> bool:
    return any(
        isinstance(message, dict) and message.get("role") == "user"
        for message in messages or []
    )


def _first_user_goal(messages: list[Any]) -> str:
    for message in messages:
        if not isinstance(message, dict) or message.get("role") != "user":
            continue
        content = message.get("content")
        if isinstance(content, list):
            content = "\n".join(
                str(part.get("text") or "")
                for part in content
                if isinstance(part, dict) and part.get("type") == "text"
            )
        if isinstance(content, str) and content.strip():
            return unwrap_goal(content).strip().replace("\n", " ")
    return ""


def title_from_turns(
    turns: list[Any], messages: list[Any] | None = None, hint: str = ""
) -> str:
    """Title from the first turn, else the first user message, else the hint."""
    for item in turns:
        if not isinstance(item, dict):
            continue
        goal = str(item.get("goal") or "").strip().replace("\n", " ")
        if goal:
            return _short_title(goal)
        if item.get("attachments"):
            return ATTACHMENTS_CHAT_TITLE
    goal = _first_user_goal(messages or []) or unwrap_goal(hint).strip().replace(
        "\n", " "
    )
    if goal:
        return _short_title(goal)
    if _has_user_message(messages):
        return ATTACHMENTS_CHAT_TITLE
    return NEW_CHAT_TITLE


def strip_message(message: dict[str, Any]) -> dict[str, Any]:
    """Drop image payloads so the cache stays small and has no host data."""
    cleaned: dict[str, Any] = {"role": message.get("role")}
    content = message.get("content")
    if isinstance(content, list):
        cleaned["content"] = [_strip_part(part) for part in content]
    elif content is not None:
        cleaned["content"] = content
    if message.get("tool_calls"):
        cleaned["tool_calls"] = message["tool_calls"]
    if message.get("tool_call_id"):
        cleaned["tool_call_id"] = message["tool_call_id"]
    return cleaned


def _strip_part(part: Any) -> Any:
    if not isinstance(part, dict):
        return part
    if part.get("type") == "image_url" or "image_url" in part:
        return {"type": "text", "text": _IMAGE_PLACEHOLDER}
    return part


def _now() -> str:
    global _last_now_ns
    ns = time.time_ns()
    if ns <= _last_now_ns:
        ns = _last_now_ns + 1
    _last_now_ns = ns
    seconds, nanos = divmod(ns, NS_PER_SECOND)
    stamp = datetime.fromtimestamp(seconds, UTC)
    return stamp.strftime("%Y-%m-%dT%H:%M:%S") + f".{nanos:09d}+00:00"


def _clean_title(title: str) -> str:
    cleaned = title.strip().replace("\n", " ")
    if not cleaned:
        return ""
    if len(cleaned) > SESSION_TITLE_MAX_CHARS:
        return cleaned[: SESSION_TITLE_MAX_CHARS - 1] + "…"
    return cleaned


def save_session(
    messages: list[dict[str, Any]],
    turns: list[dict[str, Any]],
    path: Path | None = None,
) -> None:
    target = path or session_path()
    target.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "messages": [strip_message(item) for item in messages],
        "turns": turns,
    }
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def load_session(path: Path | None = None) -> dict[str, Any]:
    target = path or session_path()
    return _read_payload(target)


def note_prompt(session: dict[str, Any]) -> str:
    """Stamp the session with the time of the latest owner prompt."""
    session["prompted_at"] = _now()
    return str(session["prompted_at"])


def save_chat(
    session: dict[str, Any], root: Path | None = None, title_hint: str = ""
) -> Path:
    folder = sessions_dir(root)
    folder.mkdir(parents=True, exist_ok=True)
    session_id = str(session.get("id") or new_session_id())
    turns = list(session.get("turns") or [])
    locked = bool(session.get("title_locked"))
    title = _clean_title(str(session.get("title") or ""))
    if not locked or not title:
        title = title_from_turns(turns, list(session.get("messages") or []), title_hint)
        locked = False
    target = folder / f"{session_id}.json"
    existing = _read_payload(target) if target.is_file() else {}
    prompted_at = _prompt_stamp(session, existing)
    payload = {
        "id": session_id,
        "title": title,
        "title_locked": locked,
        "updated_at": _now(),
        "prompted_at": prompted_at,
        "messages": [strip_message(item) for item in session.get("messages") or []],
        "turns": turns,
        SESSION_DRAFT_KEY: clean_draft(session.get(SESSION_DRAFT_KEY)),
    }
    target.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    session[SESSION_DRAFT_KEY] = payload[SESSION_DRAFT_KEY]
    session["id"] = payload["id"]
    session["title"] = payload["title"]
    session["title_locked"] = payload["title_locked"]
    session["updated_at"] = payload["updated_at"]
    session["prompted_at"] = payload["prompted_at"]
    session["messages"] = payload["messages"]
    session["turns"] = payload["turns"]
    return target


def load_chat(session_id: str, root: Path | None = None) -> dict[str, Any] | None:
    target = sessions_dir(root) / f"{session_id}.json"
    if not target.is_file():
        return None
    loaded = _read_payload(target)
    if not loaded.get("id"):
        loaded["id"] = session_id
    if "title" not in loaded:
        loaded["title"] = title_from_turns(list(loaded.get("turns") or []))
    loaded["title_locked"] = bool(loaded.get("title_locked"))
    loaded[SESSION_DRAFT_KEY] = clean_draft(loaded.get(SESSION_DRAFT_KEY))
    return loaded


def list_chats(root: Path | None = None) -> list[dict[str, str]]:
    """Newest prompt first. Opening a chat does not move it."""
    migrate_legacy_session(root)
    folder = sessions_dir(root)
    if not folder.is_dir():
        return []
    chats: list[dict[str, str]] = []
    for path in folder.glob("*.json"):
        loaded = _read_payload(path)
        session_id = str(loaded.get("id") or path.stem)
        turns = loaded.get("turns") or []
        if not isinstance(turns, list):
            turns = []
        prompted_at = str(loaded.get("prompted_at") or loaded.get("updated_at") or "")
        chats.append(
            {
                "id": session_id,
                "title": _listed_title(loaded, turns),
                "prompted_at": prompted_at,
            }
        )
    chats.sort(key=lambda item: item["prompted_at"], reverse=True)
    return chats


def migrate_legacy_session(root: Path | None = None) -> str | None:
    """Move traces/session.json into traces/sessions/ once."""
    legacy = session_path(root)
    if not legacy.is_file():
        return None
    loaded = load_session(legacy)
    messages = loaded.get("messages") or []
    turns = loaded.get("turns") or []
    session_id = None
    if messages or turns:
        chat = empty_session()
        chat["messages"] = messages
        chat["turns"] = turns
        save_chat(chat, root)
        session_id = str(chat["id"])
    legacy.replace(legacy.with_name(legacy.name + _LEGACY_MARK))
    return session_id


def apply_title(session: dict[str, Any], title: str) -> bool:
    """Lock an in-memory session to an owner-chosen title."""
    cleaned = _clean_title(title)
    if not cleaned:
        return False
    session["title"] = cleaned
    session["title_locked"] = True
    return True


def rename_chat(
    session_id: str, title: str, root: Path | None = None
) -> dict[str, Any] | None:
    """Set a locked title so later saves keep the owner-chosen name."""
    loaded = load_chat(session_id, root)
    if loaded is None:
        return None
    if not apply_title(loaded, title):
        return None
    save_chat(loaded, root)
    return loaded


def delete_chat(session_id: str, root: Path | None = None) -> bool:
    """Remove one cached chat file. Missing ids are a no-op."""
    target = sessions_dir(root) / f"{session_id}.json"
    if not target.is_file():
        return False
    target.unlink()
    return True


def chat_has_content(session: dict[str, Any]) -> bool:
    if session.get("turns") or session.get("messages"):
        return True
    return not draft_is_empty(clean_draft(session.get(SESSION_DRAFT_KEY)))


def _prompt_stamp(session: dict[str, Any], existing: dict[str, Any]) -> str:
    """Keep the last prompt time. A plain save must not make the chat new."""
    current = str(session.get("prompted_at") or "")
    if current:
        return current
    previous = str(existing.get("prompted_at") or "")
    if previous:
        return previous
    legacy = str(existing.get("updated_at") or "")
    if legacy:
        return legacy
    return _now()


def _read_payload(target: Path) -> dict[str, Any]:
    if not target.is_file():
        return {"messages": [], "turns": []}
    try:
        loaded = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"messages": [], "turns": []}
    if not isinstance(loaded, dict):
        return {"messages": [], "turns": []}
    messages = loaded.get("messages")
    turns = loaded.get("turns")
    if not isinstance(messages, list):
        messages = []
    if not isinstance(turns, list):
        turns = []
    loaded["messages"] = messages
    loaded["turns"] = turns
    return loaded
