"""Internal notes drawer on the /notes mount."""

import re
from datetime import UTC, datetime
from pathlib import Path

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    MAX_CHECKLIST_ITEMS,
    MAX_LIST_ENTRIES,
    MAX_NOTE_BODY_CHARS,
    MAX_NOTE_LABEL_CHARS,
    MAX_NOTE_NAME_CHARS,
    MAX_READ_CHARS,
    NOTE_KIND_CHECKLIST,
    NOTE_KIND_DATETIME,
    NOTE_KIND_LABELED,
    NOTE_KIND_OTHER,
    NOTE_KIND_QUICK,
    NOTE_KINDS,
    NOTE_STAMP_FORMAT,
    NOTES_MOUNT_VIRTUAL,
    STATUS_ALREADY_EXISTS,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
)
from agent_project.mounts import Store, StorePathError
from agent_project.results import ToolObservation, observation
from agent_project.write_tools import delete_file

_NOTE_NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_-]*$")
_HEADER_END = "\n\n"
_META_KIND = "kind"
_META_LABEL = "label"
_META_CREATED = "created_at"
_META_UPDATED = "updated_at"
_CHECK_OPEN = "- [ ] "
_CHECK_DONE = "- [x] "


def list_notes(store: Store, kind: str = "") -> ToolObservation:
    """List drawer notes. Optional kind filters to one folder."""
    cleaned_kind = kind.strip().casefold()
    if cleaned_kind and cleaned_kind not in NOTE_KINDS:
        return observation(STATUS_INVALID, _kind_error())
    virtual_root = (
        f"{NOTES_MOUNT_VIRTUAL}/{cleaned_kind}" if cleaned_kind else NOTES_MOUNT_VIRTUAL
    )
    try:
        _virtual, host = store.resolve(virtual_root)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error), virtual_path=virtual_root)
    if not host.exists():
        return observation(
            STATUS_OK, "No notes.", virtual_path=virtual_root, notes=[]
        )
    notes: list[dict[str, str]] = []
    for path in sorted(host.rglob("*.md")):
        if not path.is_file():
            continue
        if len(notes) >= MAX_LIST_ENTRIES:
            break
        try:
            virtual = store.to_virtual(path)
        except StorePathError:
            continue
        meta, _body = _parse_note(path.read_text(encoding="utf-8", errors="replace"))
        notes.append(
            {
                "path": virtual,
                "kind": meta.get(_META_KIND) or _kind_from_path(virtual),
                "label": meta.get(_META_LABEL) or path.stem,
                "updated_at": meta.get(_META_UPDATED) or "",
            }
        )
    if not notes:
        return observation(
            STATUS_OK, "No notes.", virtual_path=virtual_root, notes=[]
        )
    listing = "\n".join(
        f"{item['kind']} {item['path']} {item['label']}" for item in notes
    )
    return observation(
        STATUS_OK, listing, virtual_path=virtual_root, notes=notes
    )


def read_note(store: Store, path: str) -> ToolObservation:
    """Read one drawer note by virtual path."""
    try:
        virtual, host = _notes_file(store, path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if not host.is_file():
        return observation(
            STATUS_NOT_FOUND, "That note is not in the drawer.", virtual_path=virtual
        )
    text = host.read_text(encoding="utf-8", errors="replace")
    if len(text) > MAX_READ_CHARS:
        text = text[:MAX_READ_CHARS] + "\n[truncated]"
    meta, body = _parse_note(text)
    return observation(
        STATUS_OK,
        body,
        virtual_path=virtual,
        kind=meta.get(_META_KIND) or _kind_from_path(virtual),
        label=meta.get(_META_LABEL) or host.stem,
        created_at=meta.get(_META_CREATED) or "",
        updated_at=meta.get(_META_UPDATED) or "",
        body=body,
    )


def create_note(
    store: Store,
    kind: str,
    *,
    name: str = "",
    label: str = "",
    body: str = "",
    items: list[str] | None = None,
) -> ToolObservation:
    """Create a drawer note. Kind chooses folder and default naming."""
    cleaned_kind = kind.strip().casefold()
    if cleaned_kind not in NOTE_KINDS:
        return observation(STATUS_INVALID, _kind_error())
    stamp = datetime.now(UTC).strftime(NOTE_STAMP_FORMAT)
    note_name = _note_name(cleaned_kind, name, stamp)
    if note_name is None:
        return observation(
            STATUS_INVALID,
            "Note name must be letters, digits, _ or -, and not empty.",
        )
    note_label = (label.strip() or name.strip() or note_name)[:MAX_NOTE_LABEL_CHARS]
    content, error = _body_for_kind(
        cleaned_kind, body, items, stamp_body=True
    )
    if error:
        return observation(STATUS_INVALID, error)
    virtual = f"{NOTES_MOUNT_VIRTUAL}/{cleaned_kind}/{note_name}.md"
    try:
        _normalized, host = store.resolve(virtual)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error), virtual_path=virtual)
    if host.exists():
        return observation(
            STATUS_ALREADY_EXISTS,
            "That note already exists.",
            virtual_path=virtual,
        )
    now = datetime.now(UTC).isoformat()
    host.parent.mkdir(parents=True, exist_ok=True)
    host.write_text(
        _render_note(cleaned_kind, note_label, content, now, now),
        encoding="utf-8",
    )
    return observation(
        STATUS_OK,
        "Note created.",
        virtual_path=virtual,
        kind=cleaned_kind,
        label=note_label,
    )


def update_note(
    store: Store,
    path: str,
    *,
    label: str = "",
    body: str = "",
    items: list[str] | None = None,
) -> ToolObservation:
    """Replace label and/or body of an existing drawer note."""
    try:
        virtual, host = _notes_file(store, path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if not host.is_file():
        return observation(
            STATUS_NOT_FOUND, "That note is not in the drawer.", virtual_path=virtual
        )
    meta, current_body = _parse_note(
        host.read_text(encoding="utf-8", errors="replace")
    )
    kind = meta.get(_META_KIND) or _kind_from_path(virtual)
    next_label = (
        label.strip()[:MAX_NOTE_LABEL_CHARS]
        or meta.get(_META_LABEL)
        or host.stem
    )
    if items is not None or body.strip():
        content, error = _body_for_kind(kind, body, items, stamp_body=False)
        if error:
            return observation(STATUS_INVALID, error, virtual_path=virtual)
    else:
        content = current_body
    created = meta.get(_META_CREATED) or datetime.now(UTC).isoformat()
    updated = datetime.now(UTC).isoformat()
    host.write_text(
        _render_note(kind, next_label, content, created, updated),
        encoding="utf-8",
    )
    return observation(
        STATUS_OK,
        "Note updated.",
        virtual_path=virtual,
        kind=kind,
        label=next_label,
    )


def remove_note(
    store: Store, path: str, gate: ConfirmationGate
) -> ToolObservation:
    """Delete a drawer note after the owner confirms."""
    try:
        virtual, _host = _notes_file(store, path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    return delete_file(store, virtual, gate)


def _notes_file(store: Store, path: str) -> tuple[str, Path]:
    virtual, host = store.resolve(path)
    if virtual != NOTES_MOUNT_VIRTUAL and not virtual.startswith(
        f"{NOTES_MOUNT_VIRTUAL}/"
    ):
        raise StorePathError("Use a virtual path under /notes.")
    return virtual, host


def _note_name(kind: str, name: str, stamp: str) -> str | None:
    cleaned = name.strip()
    if kind == NOTE_KIND_LABELED:
        candidate = cleaned
    elif kind == NOTE_KIND_DATETIME:
        candidate = f"{cleaned}-{stamp}" if cleaned else stamp
    elif kind == NOTE_KIND_QUICK:
        candidate = cleaned or f"{NOTE_KIND_QUICK}-{stamp}"
    else:
        candidate = cleaned or f"{kind}-{stamp}"
    if (
        not candidate
        or len(candidate) > MAX_NOTE_NAME_CHARS
        or _NOTE_NAME.fullmatch(candidate) is None
    ):
        return None
    return candidate


def _body_for_kind(
    kind: str,
    body: str,
    items: list[str] | None,
    *,
    stamp_body: bool,
) -> tuple[str, str]:
    if kind == NOTE_KIND_CHECKLIST:
        rows = [item.strip() for item in (items or []) if item.strip()]
        if not rows and body.strip():
            rows = [
                line.strip()
                for line in body.splitlines()
                if line.strip()
            ]
        if not rows:
            return "", "Checklist notes need at least one item."
        if len(rows) > MAX_CHECKLIST_ITEMS:
            return "", f"Use at most {MAX_CHECKLIST_ITEMS} checklist items."
        rendered = "\n".join(_checklist_line(item) for item in rows)
        if len(rendered) > MAX_NOTE_BODY_CHARS:
            return "", f"Note body must be 1 to {MAX_NOTE_BODY_CHARS} characters."
        return rendered, ""
    cleaned = body.strip()
    if not cleaned:
        return "", f"Note body must be 1 to {MAX_NOTE_BODY_CHARS} characters."
    if len(cleaned) > MAX_NOTE_BODY_CHARS:
        return "", f"Note body must be 1 to {MAX_NOTE_BODY_CHARS} characters."
    if stamp_body and kind == NOTE_KIND_DATETIME:
        stamp = datetime.now(UTC).isoformat()
        return f"{stamp}\n{cleaned}", ""
    return cleaned, ""


def _checklist_line(item: str) -> str:
    stripped = item.strip()
    if stripped.startswith("- ["):
        return stripped
    return _CHECK_OPEN + stripped


def _kind_from_path(virtual: str) -> str:
    prefix = NOTES_MOUNT_VIRTUAL + "/"
    if not virtual.startswith(prefix):
        return NOTE_KIND_OTHER
    folder = virtual[len(prefix) :].split("/", 1)[0]
    if folder in NOTE_KINDS:
        return folder
    return NOTE_KIND_OTHER


def _kind_error() -> str:
    return "Kind must be " + ", ".join(NOTE_KINDS) + "."


def _render_note(
    kind: str, label: str, body: str, created_at: str, updated_at: str
) -> str:
    header = "\n".join(
        [
            f"{_META_KIND}: {kind}",
            f"{_META_LABEL}: {label}",
            f"{_META_CREATED}: {created_at}",
            f"{_META_UPDATED}: {updated_at}",
        ]
    )
    return header + _HEADER_END + body.strip() + "\n"


def _parse_note(text: str) -> tuple[dict[str, str], str]:
    header, sep, rest = text.partition(_HEADER_END)
    if not sep:
        return {}, text.strip()
    meta: dict[str, str] = {}
    for line in header.splitlines():
        key, colon, value = line.partition(":")
        if not colon:
            return {}, text.strip()
        meta[key.strip()] = value.strip()
    return meta, rest.strip()
