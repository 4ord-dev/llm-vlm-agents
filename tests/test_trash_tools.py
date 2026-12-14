"""Agent tools: trash is recoverable, delete is permanent, and the prompt says so."""

from __future__ import annotations

import json
from pathlib import Path

from agent_project.agent import run_agent, system_prompt
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    RESULT_TRASHED,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_OK,
    TOOL_DELETE_FILE,
    TOOL_EMPTY_TRASH,
    TOOL_LIST_TRASH,
    TOOL_TRASH_FILE,
)
from agent_project.gui.grant_text import (
    GRANT_EMPTY_TRASH,
    GRANT_MOVE_TO_TRASH,
    grant_what,
)
from agent_project.llm import MockClient
from agent_project.mounts import Store
from agent_project.tools import TOOL_SPECS, execute_tool
from agent_project.write_tools import delete_file, trash_file

TRASH_RULES = (
    "When the owner says delete/remove, use delete_file.",
    "When the owner says trash/bin/move to trash, use trash_file.",
    "prefer trash_file and say so.",
    "'get rid of'",
)


def _spec(name: str) -> str:
    for item in TOOL_SPECS:
        if item["function"]["name"] == name:
            return item["function"]["description"]
    raise AssertionError(name)


def test_the_schemas_say_files_and_folders_and_who_asks() -> None:
    delete = _spec(TOOL_DELETE_FILE)
    trash = _spec(TOOL_TRASH_FILE)
    empty = _spec(TOOL_EMPTY_TRASH)
    listing = _spec(TOOL_LIST_TRASH)
    assert "folder" in delete and "status is ok" in delete
    assert "folder" in trash and "/trash" in trash
    assert "how many items" in empty
    assert "Read only" in listing


def test_the_prompt_tells_delete_from_trash() -> None:
    text = system_prompt(False)
    assert all(rule in text for rule in TRASH_RULES)
    assert "do not claim a trash or delete" in text


def test_grants_name_the_move_and_the_count() -> None:
    assert grant_what(TOOL_TRASH_FILE, "/data/a.md") == GRANT_MOVE_TO_TRASH.format(
        path="/data/a.md"
    )
    assert grant_what(TOOL_EMPTY_TRASH, "2 items") == GRANT_EMPTY_TRASH.format(
        count="2 items"
    )


def test_a_denied_trash_moves_nothing(store: Store) -> None:
    host = Path(store.resolve("/data")[1])
    (host / "stay.md").write_text("stay\n", encoding="utf-8")
    result = trash_file(store, "/data/stay.md", ConfirmationGate())
    assert result.status == STATUS_CONFIRMATION_REQUIRED
    assert (host / "stay.md").is_file()
    assert not Path(store.resolve("/trash/stay.md")[1]).exists()


def test_delete_is_permanent_and_trash_lands_in_trash(store: Store) -> None:
    host = Path(store.resolve("/data")[1])
    (host / "gone.md").write_text("gone\n", encoding="utf-8")
    (host / "later.md").write_text("later\n", encoding="utf-8")
    folder = host / "box"
    folder.mkdir()
    (folder / "a.md").write_text("a\n", encoding="utf-8")
    gate = ConfirmationGate()
    gate.grant("delete", "/data/gone.md")
    removed = delete_file(store, "/data/gone.md", gate)
    assert removed.status == STATUS_OK
    assert json.loads(removed.text)["result"] == "deleted"
    assert not (host / "gone.md").exists()
    gate.grant("trash", "/data/later.md")
    moved = trash_file(store, "/data/later.md", gate)
    assert moved.status == STATUS_OK
    payload = json.loads(moved.text)
    assert payload["result"] == RESULT_TRASHED
    assert payload["trash"] == "/trash/later.md"
    assert Path(store.resolve("/trash/later.md")[1]).read_text(encoding="utf-8") == (
        "later\n"
    )
    gate.grant("trash", "/data/box")
    packed = trash_file(store, "/data/box", gate)
    assert packed.status == STATUS_OK
    assert Path(store.resolve("/trash/box/a.md")[1]).is_file()


def _reply(text=None, tool_calls=None) -> dict:
    return {
        "text": text,
        "tool_calls": tool_calls or [],
        "usage": {"cost": 0.001},
        "finish_reason": "stop",
    }


def test_a_fake_model_deletes_or_trashes_as_the_owner_asked(store: Store) -> None:
    host = Path(store.resolve("/data")[1])
    (host / "x.md").write_text("x\n", encoding="utf-8")
    (host / "y.md").write_text("y\n", encoding="utf-8")

    def yes(_tool: str, _subject: str) -> bool:
        return True

    run_agent(
        "delete x",
        MockClient(
            [
                _reply(
                    tool_calls=[
                        {
                            "id": "d",
                            "name": TOOL_DELETE_FILE,
                            "arguments": '{"path":"/data/x.md"}',
                        }
                    ]
                ),
                _reply(text="Deleted."),
            ]
        ),
        store,
        ask_confirm=yes,
    )
    assert not (host / "x.md").exists()
    assert not Path(store.resolve("/trash/x.md")[1]).exists()
    run_agent(
        "move y to trash",
        MockClient(
            [
                _reply(
                    tool_calls=[
                        {
                            "id": "t",
                            "name": TOOL_TRASH_FILE,
                            "arguments": '{"path":"/data/y.md"}',
                        }
                    ]
                ),
                _reply(text="Trashed."),
            ]
        ),
        store,
        ask_confirm=yes,
    )
    assert Path(store.resolve("/trash/y.md")[1]).read_text(encoding="utf-8") == "y\n"
    listed = json.loads(execute_tool(store, TOOL_LIST_TRASH, {}).text)
    assert "/trash/y.md" in {item["path"] for item in listed["items"]}
