import json
from pathlib import Path

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_DELETE,
    NOTE_KIND_CHECKLIST,
    NOTE_KIND_DATETIME,
    NOTE_KIND_LABELED,
    NOTE_KIND_QUICK,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_OK,
    TOOL_CREATE_NOTE,
    TOOL_LIST_NOTES,
    TOOL_READ_NOTE,
    TOOL_REMOVE_NOTE,
    TOOL_UPDATE_NOTE,
)
from agent_project.tools import execute_tool


def _payload(observation) -> dict:
    return json.loads(observation.text)


def test_create_list_read_update_notes(yes_gate, store) -> None:
    quick = execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {"kind": NOTE_KIND_QUICK, "body": "buy milk"},
    )
    quick_payload = _payload(quick)
    assert quick_payload["status"] == STATUS_OK
    assert str(quick.virtual_path).startswith("/notes/quick/")

    labeled = execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {
            "kind": NOTE_KIND_LABELED,
            "name": "printer",
            "label": "shop",
            "body": "A4 paper",
        },
    )
    assert _payload(labeled)["status"] == STATUS_OK
    assert labeled.virtual_path == "/notes/labeled/printer.md"

    again = execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {"kind": NOTE_KIND_LABELED, "name": "printer", "body": "dup"},
    )
    assert _payload(again)["status"] == STATUS_ALREADY_EXISTS

    timed = execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {"kind": NOTE_KIND_DATETIME, "name": "standup", "body": "sync"},
    )
    assert _payload(timed)["status"] == STATUS_OK
    assert "standup-" in str(timed.virtual_path)

    checks = execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {
            "kind": NOTE_KIND_CHECKLIST,
            "name": "errands",
            "items": ["keys", "mail"],
        },
    )
    assert _payload(checks)["status"] == STATUS_OK
    listing = execute_tool(store, TOOL_LIST_NOTES, {"kind": NOTE_KIND_LABELED})
    list_payload = _payload(listing)
    assert list_payload["status"] == STATUS_OK
    assert any(
        item["path"] == "/notes/labeled/printer.md"
        for item in list_payload["notes"]
    )

    read = execute_tool(
        store, TOOL_READ_NOTE, {"path": "/notes/labeled/printer.md"}
    )
    read_payload = _payload(read)
    assert "A4 paper" in read_payload["body"]

    updated = execute_tool(
        store,
        TOOL_UPDATE_NOTE,
        {"path": "/notes/labeled/printer.md", "body": "A3 paper"},
        gate=yes_gate,
    )
    assert _payload(updated)["status"] == STATUS_OK
    host = Path(store.resolve("/notes/labeled/printer.md")[1])
    assert "A3 paper" in host.read_text(encoding="utf-8")


def test_remove_note_needs_grant(store) -> None:
    created = execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {"kind": NOTE_KIND_QUICK, "name": "temp", "body": "scratch"},
    )
    virtual = created.virtual_path
    gate = ConfirmationGate()
    blocked = execute_tool(
        store, TOOL_REMOVE_NOTE, {"path": virtual}, gate=gate
    )
    assert _payload(blocked)["status"] == STATUS_CONFIRMATION_REQUIRED
    gate.grant(ACTION_DELETE, virtual)
    deleted = execute_tool(
        store, TOOL_REMOVE_NOTE, {"path": virtual}, gate=gate
    )
    assert _payload(deleted)["status"] == STATUS_OK
    assert not store.resolve(virtual)[1].exists()
