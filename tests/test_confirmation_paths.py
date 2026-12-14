"""Every sensitive tool goes through the same owner confirmation in run_agent."""

import json
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook

import agent_project.tools as tools_module
from agent_project.agent import run_agent
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    BAK_SUFFIX,
    DESK_MCP_SUBJECT,
    MCP_CALL_SUBJECT,
    NOTE_KIND_LABELED,
    SENSITIVE_TOOLS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
    STATUS_OK,
    TOOL_ACTIONS,
    TOOL_ADD_MCP_SERVER,
    TOOL_ADD_SHEET,
    TOOL_CALL_MCP_TOOL,
    TOOL_CANCEL_PRINT_JOB,
    TOOL_CREATE_DOCUMENT,
    TOOL_CREATE_NOTE,
    TOOL_CREATE_SPREADSHEET,
    TOOL_DELETE_FILE,
    TOOL_EDIT_DOCUMENT,
    TOOL_EMPTY_TRASH,
    TOOL_PRINT_DOCUMENT,
    TOOL_REMOVE_MCP_SERVER,
    TOOL_REMOVE_NOTE,
    TOOL_RUN_SHELL,
    TOOL_SET_DESK_MCP,
    TOOL_TRASH_FILE,
    TOOL_UPDATE_MCP_SERVER,
    TOOL_UPDATE_NOTE,
    TOOL_WRITE_CELLS,
    TOOL_WRITE_TEXT_FILE,
    WRITE_MODE_REPLACE,
)
from agent_project.llm import MockClient
from agent_project.mounts import Store
from agent_project.results import observation
from agent_project.tools import execute_tool

NOTE_PATH = "/notes/labeled/old.md"
FILE_PATH = "/data/old-file.md"
FINAL_ANSWER = "Done."


@dataclass
class Case:
    tool: str
    arguments: dict
    subject: str
    prepare: Callable[[Store], None]
    happened: Callable[[Store, list[str]], bool]


def _make_note(store: Store) -> None:
    execute_tool(
        store,
        TOOL_CREATE_NOTE,
        {"kind": NOTE_KIND_LABELED, "name": "old", "label": "old", "body": "v1"},
    )


def _make_file(store: Store) -> None:
    host = Path(store.resolve("/data")[1])
    (host / "old-file.md").write_text("bye\n", encoding="utf-8")


def _text_replaced(store: Store, _calls: list[str]) -> bool:
    host = Path(store.resolve(FILE_PATH)[1])
    backup = host.with_name(host.name + BAK_SUFFIX)
    return host.read_text(encoding="utf-8") == "chapter\n" and backup.is_file()


DOC_PATH = "/data/doc.docx"
SHEET_PATH = "/data/book.xlsx"


def _make_doc(store: Store) -> None:
    execute_tool(
        store,
        TOOL_CREATE_DOCUMENT,
        {"path": DOC_PATH, "blocks": [{"type": "paragraph", "text": "old text"}]},
    )


def _make_sheet(store: Store) -> None:
    execute_tool(
        store,
        TOOL_CREATE_SPREADSHEET,
        {"path": SHEET_PATH, "sheets": [{"name": "S", "rows": [["a"]]}]},
    )


def _doc_text(store: Store) -> str:
    document = Document(str(store.resolve(DOC_PATH)[1]))
    return " ".join(p.text for p in document.paragraphs)


def _sheet_names(store: Store) -> list[str]:
    return load_workbook(store.resolve(SHEET_PATH)[1]).sheetnames


def _nothing(_store: Store) -> None:
    return None


def _note_body(store: Store) -> str:
    return Path(store.resolve(NOTE_PATH)[1]).read_text(encoding="utf-8")


CASES = [
    Case(
        TOOL_DELETE_FILE,
        {"path": FILE_PATH},
        FILE_PATH,
        _make_file,
        lambda store, _calls: not Path(store.resolve(FILE_PATH)[1]).exists(),
    ),
    Case(
        TOOL_TRASH_FILE,
        {"path": "/data/trash-me.md"},
        "/data/trash-me.md",
        lambda store: (store.resolve("/data")[1] / "trash-me.md").write_text(
            "keep\n", encoding="utf-8"
        ),
        lambda store, _calls: (
            not Path(store.resolve("/data/trash-me.md")[1]).exists()
            and Path(store.resolve("/trash/trash-me.md")[1]).is_file()
        ),
    ),
    Case(
        TOOL_EMPTY_TRASH,
        {},
        "1 item",
        lambda store: (store.resolve("/trash")[1] / "old.txt").write_text(
            "old\n", encoding="utf-8"
        ),
        lambda store, _calls: not any(Path(store.resolve("/trash")[1]).iterdir()),
    ),
    Case(
        TOOL_WRITE_TEXT_FILE,
        {"path": FILE_PATH, "content": "chapter", "mode": WRITE_MODE_REPLACE},
        FILE_PATH,
        _make_file,
        _text_replaced,
    ),
    Case(
        TOOL_REMOVE_NOTE,
        {"path": NOTE_PATH},
        NOTE_PATH,
        _make_note,
        lambda store, _calls: not Path(store.resolve(NOTE_PATH)[1]).exists(),
    ),
    Case(
        TOOL_UPDATE_NOTE,
        {"path": NOTE_PATH, "body": "v2"},
        NOTE_PATH,
        _make_note,
        lambda store, _calls: "v2" in _note_body(store),
    ),
    Case(
        TOOL_RUN_SHELL,
        {"command": "mkdir newdir", "cwd": "/data"},
        "/data $ mkdir newdir",
        _nothing,
        lambda store, _calls: Path(store.resolve("/data")[1], "newdir").is_dir(),
    ),
    Case(
        TOOL_EDIT_DOCUMENT,
        {
            "path": DOC_PATH,
            "ops": [{"op": "replace_text", "find": "old", "replace": "new"}],
        },
        DOC_PATH,
        _make_doc,
        lambda store, _calls: "new text" in _doc_text(store),
    ),
    Case(
        TOOL_WRITE_CELLS,
        {"path": SHEET_PATH, "sheet": "S", "start_cell": "A2", "rows": [["b"]]},
        SHEET_PATH,
        _make_sheet,
        lambda store, _calls: (
            load_workbook(store.resolve(SHEET_PATH)[1])["S"]["A2"].value == "b"
        ),
    ),
    Case(
        TOOL_ADD_SHEET,
        {"path": SHEET_PATH, "name": "T"},
        SHEET_PATH,
        _make_sheet,
        lambda store, _calls: _sheet_names(store) == ["S", "T"],
    ),
    Case(
        TOOL_ADD_MCP_SERVER,
        {"name": "ping", "transport": "stdio", "command": "python"},
        "ping",
        _nothing,
        lambda _store, calls: TOOL_ADD_MCP_SERVER in calls,
    ),
    Case(
        TOOL_UPDATE_MCP_SERVER,
        {"name": "ping", "new_name": "pong"},
        "ping",
        _nothing,
        lambda _store, calls: TOOL_UPDATE_MCP_SERVER in calls,
    ),
    Case(
        TOOL_REMOVE_MCP_SERVER,
        {"name": "ping"},
        "ping",
        _nothing,
        lambda _store, calls: TOOL_REMOVE_MCP_SERVER in calls,
    ),
    Case(
        TOOL_SET_DESK_MCP,
        {"enabled": True},
        DESK_MCP_SUBJECT.format(state="on"),
        _nothing,
        lambda _store, calls: TOOL_SET_DESK_MCP in calls,
    ),
    Case(
        TOOL_CALL_MCP_TOOL,
        {"server": "ping", "tool": "ping", "arguments_json": "{}"},
        MCP_CALL_SUBJECT.format(server="ping", tool="ping"),
        _nothing,
        lambda _store, calls: TOOL_CALL_MCP_TOOL in calls,
    ),
]
OUTWARD_FUNCTIONS = {
    TOOL_ADD_MCP_SERVER: "add_mcp_server",
    TOOL_UPDATE_MCP_SERVER: "update_mcp_server",
    TOOL_REMOVE_MCP_SERVER: "remove_mcp_server",
    TOOL_SET_DESK_MCP: "set_desk_mcp",
    TOOL_CALL_MCP_TOOL: "call_mcp_tool",
}


@pytest.fixture
def outward_calls(monkeypatch) -> list[str]:
    """Replace the network/process tools with recorders; they never run for real."""
    calls: list[str] = []

    def recorder(tool: str):
        def record(*_args, **_kwargs):
            calls.append(tool)
            return observation(STATUS_OK, "ok")

        return record

    for tool, function in OUTWARD_FUNCTIONS.items():
        monkeypatch.setattr(tools_module, function, recorder(tool))
    return calls


def _reply(tool_calls=None, text=None) -> dict:
    return {
        "text": text,
        "tool_calls": tool_calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": "stop",
    }


def _run(case: Case, store: Store, tmp_path: Path, ask, gate=None, extra=None):
    case.prepare(store)
    call = {
        "id": "call_1",
        "name": case.tool,
        "arguments": json.dumps({**case.arguments, **(extra or {})}),
    }
    client = MockClient([_reply([call]), _reply(text=FINAL_ANSWER)])
    trace = tmp_path / "trace.jsonl"
    run_agent(
        "do it",
        client,
        store,
        trace_path=trace,
        ask_confirm=ask,
        gate=gate,
    )
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    tool_events = [e["payload"] for e in events if e["event"] == "tool"]
    return [e["status"] for e in tool_events]


def _ids(cases):
    return [case.tool for case in cases]


def test_every_sensitive_tool_has_a_case() -> None:
    # The print tools need a print context; tests/test_printing.py covers them.
    printing = {TOOL_PRINT_DOCUMENT, TOOL_CANCEL_PRINT_JOB}
    assert {case.tool for case in CASES} | printing == set(SENSITIVE_TOOLS)
    assert set(TOOL_ACTIONS) == set(SENSITIVE_TOOLS)


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_owner_yes_runs_the_tool_and_consumes_the_grant(
    case, store, tmp_path, outward_calls
) -> None:
    asked: list[tuple[str, str]] = []
    gate = ConfirmationGate()

    def ask(tool: str, subject: str) -> bool:
        asked.append((tool, subject))
        return True

    statuses = _run(case, store, tmp_path, ask, gate=gate)

    assert asked == [(case.tool, case.subject)]
    assert statuses == [STATUS_OK]
    assert case.happened(store, outward_calls)
    assert not gate.is_granted(TOOL_ACTIONS[case.tool], case.subject)


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_owner_no_leaves_everything_untouched(
    case, store, tmp_path, outward_calls
) -> None:
    statuses = _run(case, store, tmp_path, lambda _tool, _subject: False)

    assert statuses == [STATUS_DENIED]
    assert not case.happened(store, outward_calls)


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_without_an_owner_dialog_the_tool_stays_blocked(
    case, store, tmp_path, outward_calls
) -> None:
    statuses = _run(case, store, tmp_path, None)

    assert statuses == [STATUS_CONFIRMATION_REQUIRED]
    assert not case.happened(store, outward_calls)


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_model_cannot_grant_itself(case, store, tmp_path, outward_calls) -> None:
    statuses = _run(
        case, store, tmp_path, None, extra={"confirmed": True, "confirm": "yes"}
    )

    assert STATUS_OK not in statuses
    assert not case.happened(store, outward_calls)


@pytest.mark.parametrize("case", CASES, ids=_ids(CASES))
def test_a_granted_call_cannot_be_replayed(
    case, store, tmp_path, outward_calls
) -> None:
    gate = ConfirmationGate()
    _run(case, store, tmp_path, lambda _tool, _subject: True, gate=gate)

    replay = execute_tool(store, case.tool, case.arguments, gate=gate)

    assert replay.status != STATUS_OK


def test_remove_note_can_succeed_through_the_agent_loop(store, tmp_path) -> None:
    """The feedback bug: only delete_file could be confirmed, remove_note never."""
    _make_note(store)
    call = {
        "id": "call_1",
        "name": TOOL_REMOVE_NOTE,
        "arguments": json.dumps({"path": NOTE_PATH}),
    }
    client = MockClient([_reply([call]), _reply(text=FINAL_ANSWER)])

    result = run_agent(
        "remove the old note",
        client,
        store,
        ask_confirm=lambda _tool, _subject: True,
    )

    assert result.answer == FINAL_ANSWER
    assert not Path(store.resolve(NOTE_PATH)[1]).exists()


class _Recording:
    def __init__(self, responses: list[dict]) -> None:
        self.seen: list[list[dict]] = []
        self._left = list(responses)

    def complete(self, messages, tools=None, *, parallel_tool_calls=None):
        self.seen.append(json.loads(json.dumps(messages)))
        return self._left.pop(0)


def test_a_denied_confirmation_reaches_the_model(
    qapp, fake_cups, checks, store, tmp_path
) -> None:
    host = Path(store.resolve("/data")[1])
    (host / "old-file.md").write_text("bye\n", encoding="utf-8")
    prepared = json.loads(
        execute_tool(store, "prepare_print", {"text": "hello"}, policy=checks).text
    )
    calls = [
        {
            "id": "c_print",
            "name": TOOL_PRINT_DOCUMENT,
            "arguments": json.dumps({"print_id": prepared["print_id"]}),
        },
        {
            "id": "c_delete",
            "name": TOOL_DELETE_FILE,
            "arguments": json.dumps({"path": FILE_PATH}),
        },
    ]
    client = _Recording([_reply(calls), _reply(text=FINAL_ANSWER)])
    trace = tmp_path / "trace.jsonl"
    result = run_agent(
        "print it and delete the file",
        client,
        store,
        trace_path=trace,
        ask_confirm=lambda *_args: False,
        policy=checks,
    )
    assert result.answer == FINAL_ANSWER
    tool_messages = [item for item in client.seen[1] if item["role"] == "tool"]
    assert len(tool_messages) == 2
    for message in tool_messages:
        body = json.loads(message["content"])
        assert body["status"] == STATUS_DENIED and body["denied_by_user"] is True
        assert "until the owner confirms" not in message["content"]
    events = [json.loads(line) for line in trace.read_text().splitlines()]
    answers = [
        event["payload"]["answer"]
        for event in events
        if event["event"] == "confirmation"
    ]
    assert answers == ["no", "no"]
    assert (host / "old-file.md").exists()
