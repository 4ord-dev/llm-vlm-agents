"""Group saved chats under Today, Yesterday and Older for the chat list."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from agent_project.consts import GUI_GROUP_OLDER, GUI_GROUP_TODAY, GUI_GROUP_YESTERDAY

_STAMP_CHARS = 19
_STAMP_FORMAT = "%Y-%m-%dT%H:%M:%S"


def _local_day(prompted_at: str) -> datetime | None:
    """The local calendar day of a stored UTC stamp, or None if unreadable."""
    try:
        stamp = datetime.strptime(prompted_at[:_STAMP_CHARS], _STAMP_FORMAT)
    except ValueError:
        return None
    return stamp.replace(tzinfo=UTC).astimezone()


def group_chats(
    chats: list[dict[str, str]], query: str = "", now: datetime | None = None
) -> list[tuple[str, list[dict[str, str]]]]:
    """Chats (newest first) in labelled groups. Empty groups are left out.

    `query` filters by title, ignoring case.
    """
    today = (now or datetime.now().astimezone()).date()
    needle = query.strip().casefold()
    groups: dict[str, list[dict[str, str]]] = {
        GUI_GROUP_TODAY: [],
        GUI_GROUP_YESTERDAY: [],
        GUI_GROUP_OLDER: [],
    }
    for chat in chats:
        if needle and needle not in str(chat.get("title", "")).casefold():
            continue
        stamp = _local_day(str(chat.get("prompted_at", "")))
        day = stamp.date() if stamp else None
        if day == today:
            groups[GUI_GROUP_TODAY].append(chat)
        elif day == today - timedelta(days=1):
            groups[GUI_GROUP_YESTERDAY].append(chat)
        else:
            groups[GUI_GROUP_OLDER].append(chat)
    return [(label, items) for label, items in groups.items() if items]
