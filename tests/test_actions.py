import json
from pathlib import Path

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_DELETE,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TOOL_CREATE_FILE,
    TOOL_DELETE_FILE,
    TOOL_RENAME_FILE,
    TOOL_SEARCH_STORE,
)
from agent_project.tools import execute_tool


def _payload(observation) -> dict:
    return json.loads(observation.text)


def test_search_not_found_then_create_file(store) -> None:
    missing = execute_tool(store, TOOL_SEARCH_STORE, {"query": "paper-order-xyz"})
    assert _payload(missing)["status"] == STATUS_NOT_FOUND

    created = execute_tool(
        store,
        TOOL_CREATE_FILE,
        {"path": "/data/paper-order-xyz.txt", "body": "Buy printer paper"},
    )
    assert _payload(created)["status"] == STATUS_OK
    assert created.virtual_path == "/data/paper-order-xyz.txt"
    host = Path(store.resolve(created.virtual_path)[1])
    assert "Buy printer paper" in host.read_text(encoding="utf-8")

    again = execute_tool(
        store,
        TOOL_CREATE_FILE,
        {"path": "/data/paper-order-xyz.txt", "body": "Buy printer paper"},
    )
    assert _payload(again)["status"] == STATUS_ALREADY_EXISTS


def test_rename_file_moves_a_mounted_file(store) -> None:
    execute_tool(
        store,
        TOOL_CREATE_FILE,
        {"path": "/data/old-name.txt", "body": "keep me"},
    )
    renamed = execute_tool(
        store,
        TOOL_RENAME_FILE,
        {"path": "/data/old-name.txt", "new_path": "/data/new-name.txt"},
    )
    assert _payload(renamed)["status"] == STATUS_OK
    assert renamed.virtual_path == "/data/new-name.txt"
    assert not store.resolve("/data/old-name.txt")[1].exists()
    assert "keep me" in store.resolve("/data/new-name.txt")[1].read_text(
        encoding="utf-8"
    )


def test_delete_requires_python_grant(store) -> None:
    execute_tool(
        store,
        TOOL_CREATE_FILE,
        {"path": "/data/draft.txt", "body": "temporary"},
    )
    virtual = "/data/draft.txt"
    gate = ConfirmationGate()

    blocked = execute_tool(store, TOOL_DELETE_FILE, {"path": virtual}, gate=gate)
    assert _payload(blocked)["status"] == STATUS_CONFIRMATION_REQUIRED
    assert store.resolve(virtual)[1].is_file()

    gate.grant(ACTION_DELETE, virtual)
    deleted = execute_tool(store, TOOL_DELETE_FILE, {"path": virtual}, gate=gate)
    assert _payload(deleted)["status"] == STATUS_OK
    assert not store.resolve(virtual)[1].exists()
