"""Repeated failures stop the run, and a done-claim needs a real change."""

import json

from agent_project.agent import run_agent
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    HONESTY_LINE,
    STOP_REPEATED_TOOLS,
    TOOL_WRITE_TEXT_FILE,
)
from agent_project.llm import MockClient
from agent_project.tools import execute_tool

_DOC = {
    "path": "/data/draft.docx",
    "blocks": [{"type": "paragraph", "text": "hi"}],
}


def _tool(index: int, name: str, arguments: dict) -> dict:
    return {
        "text": "",
        "tool_calls": [
            {"id": str(index), "name": name, "arguments": json.dumps(arguments)}
        ],
        "usage": {"cost": 0},
    }


def test_repeated_create_document_stops_at_three(store) -> None:
    store.resolve("/data/draft.docx")[1].write_bytes(b"")
    replies = [_tool(index, "create_document", _DOC) for index in range(4)]
    done = {"text": "I have updated draft.md.", "tool_calls": [], "usage": {"cost": 0}}
    replies.append(done)
    messages: list[dict] = []
    result = run_agent(
        "add the articles", MockClient(replies), store, messages=messages
    )
    assert result.steps == 3
    assert result.stop_reason == STOP_REPEATED_TOOLS
    assert "already exists" not in result.answer
    assert "Stopped: the same call" not in result.answer
    transcript = " ".join(str(item.get("content")) for item in messages)
    assert "already exists" in transcript
    notes = [item.get("content") for item in messages if item.get("role") == "user"]
    assert any("tell the user it failed" in str(note) for note in notes)


def test_done_claim_without_a_change_adds_the_system_line(store) -> None:
    client = MockClient(
        [{"text": "I have updated draft.md.", "tool_calls": [], "usage": {"cost": 0}}]
    )
    result = run_agent("add a chapter", client, store)
    assert result.system_line == HONESTY_LINE
    assert HONESTY_LINE not in result.answer


def test_append_to_draft_changes_the_file(store) -> None:
    result = execute_tool(
        store,
        TOOL_WRITE_TEXT_FILE,
        {"path": "/data/inbox.md", "content": "chapter", "mode": "append"},
        gate=ConfirmationGate(),
    )
    assert result.status == "ok"
    text = store.resolve("/data/inbox.md")[1].read_text(encoding="utf-8")
    assert "Hallway closet" in text
    assert text.endswith("chapter\n")


def test_a_real_change_may_claim_it_was_done(store) -> None:
    replies = [
        _tool(
            1,
            TOOL_WRITE_TEXT_FILE,
            {"path": "/data/inbox.md", "content": "more", "mode": "append"},
        ),
        {"text": "I have updated inbox.md.", "tool_calls": [], "usage": {"cost": 0}},
    ]
    result = run_agent("add a line", MockClient(replies), store)
    assert result.system_line == ""
    assert "write_text_file ok" in result.tool_summary
