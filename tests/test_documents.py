"""docx/xlsx/csv tools: round trips, edits behind the owner's grant, PDF export."""

import json
import re
from pathlib import Path

import pytest
from docx import Document
from openpyxl import load_workbook

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_OVERWRITE,
    STATUS_ALREADY_EXISTS,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_INVALID,
    STATUS_OK,
    TOOL_ACTIONS,
    TOOL_ADD_SHEET,
    TOOL_CREATE_DOCUMENT,
    TOOL_CREATE_SPREADSHEET,
    TOOL_EDIT_DOCUMENT,
    TOOL_EXPORT_PDF,
    TOOL_READ_DOCUMENT,
    TOOL_READ_SHEET,
    TOOL_WRITE_CELLS,
)
from agent_project.documents.constants import NOTHING_FOUND
from agent_project.mounts import Store
from agent_project.policy import PolicyState
from agent_project.tools import execute_tool, specs_for

DOC = "/data/report.docx"
SHEET = "/data/table.xlsx"
BLOCKS = [
    {"type": "heading", "text": "Intro", "level": 1},
    {"type": "paragraph", "text": "Hello old world", "bold": True},
    {"type": "bullets", "items": ["one", "two"]},
    {"type": "numbered", "items": ["first"]},
    {"type": "table", "rows": [["a", "b"], ["1", "2"]]},
    {"type": "page_break"},
    {"type": "heading", "text": "End", "level": 1},
]


def _run(store: Store, tool: str, arguments: dict, gate=None):
    result = execute_tool(store, tool, arguments, gate=gate, policy=PolicyState())
    return result.status, json.loads(result.text)


def _host(store: Store, path: str) -> Path:
    return Path(store.resolve(path)[1])


def _granted(path: str) -> ConfirmationGate:
    gate = ConfirmationGate()
    gate.grant(ACTION_OVERWRITE, path)
    return gate


def _make_doc(store: Store) -> None:
    status, _ = _run(
        store, TOOL_CREATE_DOCUMENT, {"path": DOC, "title": "Report", "blocks": BLOCKS}
    )
    assert status == STATUS_OK


def _make_sheet(store: Store) -> None:
    sheets = [{"name": "Data", "rows": [["n", "v"], ["a", "5"], ["b", "7"]]}]
    status, _ = _run(store, TOOL_CREATE_SPREADSHEET, {"path": SHEET, "sheets": sheets})
    assert status == STATUS_OK


def test_docx_create_then_read_round_trip(store) -> None:
    _make_doc(store)
    status, payload = _run(store, TOOL_READ_DOCUMENT, {"path": DOC})
    assert status == STATUS_OK
    kinds = [block["type"] for block in payload["blocks"]]
    assert kinds[0] == "heading" and "table" in kinds and "page_break" in kinds
    assert "bullet" in kinds and "numbered_item" in kinds
    assert "Hello old world" in payload["text"]
    table = next(b for b in payload["blocks"] if b["type"] == "table")
    assert table["rows"] == [["a", "b"], ["1", "2"]]


def test_read_document_pages(store) -> None:
    _make_doc(store)
    _, payload = _run(store, TOOL_READ_DOCUMENT, {"path": DOC, "limit": 3})
    assert len(payload["blocks"]) == 3 and payload["next_offset"] == 3
    _, rest = _run(store, TOOL_READ_DOCUMENT, {"path": DOC, "offset": 3})
    assert rest["blocks"][0]["index"] == 3


def test_create_never_replaces_an_existing_file(store) -> None:
    _make_doc(store)
    status, _ = _run(store, TOOL_CREATE_DOCUMENT, {"path": DOC, "blocks": BLOCKS})
    assert status == STATUS_ALREADY_EXISTS


def _raw(store: Store, arguments: dict) -> str:
    return execute_tool(
        store, TOOL_CREATE_DOCUMENT, arguments, policy=PolicyState()
    ).text


def test_bad_block_leaves_no_file(store) -> None:
    assert "Tool error" in _raw(store, {"path": DOC, "blocks": [{"type": "heading"}]})
    assert not _host(store, DOC).exists()


def test_a_path_outside_the_mounts_is_refused(store) -> None:
    for tool, arguments in (
        (TOOL_CREATE_DOCUMENT, {"path": "/etc/x.docx", "blocks": BLOCKS}),
        (TOOL_CREATE_DOCUMENT, {"path": "/data/../x.docx", "blocks": BLOCKS}),
        (TOOL_READ_DOCUMENT, {"path": "/Users/me/x.docx"}),
        (TOOL_READ_SHEET, {"path": "/tmp/x.xlsx"}),
    ):
        status, _ = _run(store, tool, arguments)
        assert status == STATUS_INVALID


@pytest.mark.parametrize(
    ("tool", "arguments"),
    [
        (
            TOOL_EDIT_DOCUMENT,
            {
                "path": DOC,
                "ops": [{"op": "replace_text", "find": "old", "replace": "new"}],
            },
        ),
        (
            TOOL_WRITE_CELLS,
            {"path": SHEET, "sheet": "Data", "start_cell": "A1", "rows": [["x"]]},
        ),
        (TOOL_ADD_SHEET, {"path": SHEET, "name": "More"}),
    ],
)
def test_changing_an_existing_file_needs_the_grant(store, tool, arguments) -> None:
    _make_doc(store)
    _make_sheet(store)
    before = {p: _host(store, p).read_bytes() for p in (DOC, SHEET)}
    status, _ = _run(store, tool, arguments)
    assert status == STATUS_CONFIRMATION_REQUIRED
    assert before == {p: _host(store, p).read_bytes() for p in (DOC, SHEET)}
    assert TOOL_ACTIONS[tool] == ACTION_OVERWRITE


def test_replace_text_counts_and_formatting(store) -> None:
    _make_doc(store)
    ops = [{"op": "replace_text", "find": "o", "replace": "0", "count": 3}]
    status, payload = _run(
        store, TOOL_EDIT_DOCUMENT, {"path": DOC, "ops": ops}, _granted(DOC)
    )
    assert status == STATUS_OK and "3 replaced" in payload["message"]
    text = " ".join(p.text for p in Document(str(_host(store, DOC))).paragraphs)
    assert text.count("0") == 3
    ops = [{"op": "replace_text", "find": "old", "replace": "new"}]
    _run(store, TOOL_EDIT_DOCUMENT, {"path": DOC, "ops": ops}, _granted(DOC))
    paragraphs = Document(str(_host(store, DOC))).paragraphs
    run = next(r for p in paragraphs for r in p.runs if "Hell" in r.text)
    assert run.bold


def test_replace_text_not_found_changes_nothing(store) -> None:
    _make_doc(store)
    ops = [{"op": "replace_text", "find": "zzz", "replace": "x"}]
    status, payload = _run(
        store, TOOL_EDIT_DOCUMENT, {"path": DOC, "ops": ops}, _granted(DOC)
    )
    assert status == STATUS_INVALID and payload["message"] == NOTHING_FOUND


def test_append_insert_and_delete(store) -> None:
    _make_doc(store)
    ops = [
        {"op": "append", "block": {"type": "paragraph", "text": "Tail"}},
        {
            "op": "insert_after_heading",
            "heading": "intro",
            "block": {"type": "paragraph", "text": "Inserted"},
        },
    ]
    status, _ = _run(
        store, TOOL_EDIT_DOCUMENT, {"path": DOC, "ops": ops}, _granted(DOC)
    )
    assert status == STATUS_OK
    _, payload = _run(store, TOOL_READ_DOCUMENT, {"path": DOC, "limit": 50})
    texts = [b.get("text") for b in payload["blocks"]]
    assert texts[texts.index("Intro") + 1] == "Inserted"
    assert texts[-1] == "Tail"
    index = texts.index("Inserted")
    status, _ = _run(
        store,
        TOOL_EDIT_DOCUMENT,
        {"path": DOC, "ops": [{"op": "delete_paragraph", "index": index}]},
        _granted(DOC),
    )
    assert status == STATUS_OK
    _, after = _run(store, TOOL_READ_DOCUMENT, {"path": DOC, "limit": 50})
    assert "Inserted" not in [b.get("text") for b in after["blocks"]]


def test_unknown_heading_is_reported(store) -> None:
    _make_doc(store)
    ops = [
        {
            "op": "insert_after_heading",
            "heading": "Nope",
            "block": {"type": "paragraph", "text": "x"},
        }
    ]
    status, _ = _run(
        store, TOOL_EDIT_DOCUMENT, {"path": DOC, "ops": ops}, _granted(DOC)
    )
    assert status == STATUS_INVALID


def test_xlsx_round_trip_numbers_and_formulas(store) -> None:
    _make_sheet(store)
    gate = _granted(SHEET)
    status, _ = _run(
        store,
        TOOL_WRITE_CELLS,
        {
            "path": SHEET,
            "sheet": "Data",
            "start_cell": "A4",
            "rows": [["sum", "=SUM(B2:B3)"]],
        },
        gate,
    )
    assert status == STATUS_OK
    workbook = load_workbook(_host(store, SHEET))
    assert workbook["Data"]["B2"].value == 5
    assert workbook["Data"]["B4"].value == "=SUM(B2:B3)"
    assert workbook["Data"]["A1"].font.bold
    _, payload = _run(store, TOOL_READ_SHEET, {"path": SHEET})
    assert payload["rows"][3] == ["sum", "=SUM(B2:B3)"]
    assert payload["sheets"] == ["Data"]


def test_read_sheet_range_and_unknown_sheet(store) -> None:
    _make_sheet(store)
    _, payload = _run(store, TOOL_READ_SHEET, {"path": SHEET, "cell_range": "A2:B3"})
    assert payload["rows"] == [["a", "5"], ["b", "7"]]
    status, _ = _run(store, TOOL_READ_SHEET, {"path": SHEET, "sheet": "Nope"})
    assert status == STATUS_INVALID


def test_add_sheet_and_duplicate(store) -> None:
    _make_sheet(store)
    status, _ = _run(
        store, TOOL_ADD_SHEET, {"path": SHEET, "name": "More"}, _granted(SHEET)
    )
    assert status == STATUS_OK
    assert load_workbook(_host(store, SHEET)).sheetnames == ["Data", "More"]
    status, _ = _run(
        store, TOOL_ADD_SHEET, {"path": SHEET, "name": "More"}, _granted(SHEET)
    )
    assert status == STATUS_INVALID


def test_csv_with_semicolons_and_bom(store) -> None:
    _host(store, "/data").mkdir(parents=True, exist_ok=True)
    _host(store, "/data/t.csv").write_bytes("name;qty\nкава;3\n".encode())
    status, payload = _run(store, TOOL_READ_SHEET, {"path": "/data/t.csv"})
    assert status == STATUS_OK
    assert payload["rows"] == [["name", "qty"], ["кава", "3"]]


@pytest.mark.parametrize("source", ["docx", "xlsx"])
def test_export_pdf_has_pages(qapp, store, source) -> None:
    _make_doc(store)
    _make_sheet(store)
    path = DOC if source == "docx" else SHEET
    status, payload = _run(store, TOOL_EXPORT_PDF, {"path": path})
    assert status == STATUS_OK and payload["pages"] > 0
    pdf = _host(store, path.rsplit(".", 1)[0] + ".pdf").read_bytes()
    assert len(re.findall(rb"/Type\s*/Page(?!s)", pdf)) == payload["pages"]
    status, _ = _run(store, TOOL_EXPORT_PDF, {"path": path})
    assert status == STATUS_ALREADY_EXISTS


def test_the_tools_are_offered_to_the_model() -> None:
    hidden = {spec["function"]["name"] for spec in specs_for(PolicyState())}
    assert TOOL_CREATE_DOCUMENT not in hidden
    names = {
        spec["function"]["name"] for spec in specs_for(PolicyState(documents=True))
    }
    assert {TOOL_CREATE_DOCUMENT, TOOL_READ_SHEET, TOOL_EXPORT_PDF} <= names


def test_window_shows_a_file_card_and_opens_it(make_window, monkeypatch) -> None:
    from agent_project.gui.file_card import FileCard

    window = make_window()
    opened: list[object] = []
    monkeypatch.setattr(
        "agent_project.gui.app.open_actions.open_host", lambda host: opened.append(host)
    )
    host = _host(window._chat.store, "/data/made.docx")
    host.write_bytes(b"x")
    window._show_tool(
        "create_document",
        "{}",
        json.dumps(
            {
                "status": "ok",
                "message": "Document created: 2 block(s).",
                "path": "/data/made.docx",
                "file_kind": "document",
            }
        ),
    )
    card = window.findChildren(FileCard)[0]
    assert card.name_label.text() == "made.docx"
    assert "2 block" in card.detail_label.text()
    card.open_button.click()
    assert opened == [host]


MODEL_BLOCKS = [
    {"type": "heading", "value": "Quarterly report", "level": 1},
    {"type": "paragraph", "content": "All numbers are in thousands."},
    {"type": "bullets", "value": "first\nsecond"},
    {"type": "numbered", "body": ["one", 2, {"text": "three"}]},
    {"type": "table", "value": {"rows": [["Name", 1], [{"text": "Bolt"}, 2.5]]}},
]


def test_value_content_body_become_the_right_field(store) -> None:
    status, _ = _run(store, TOOL_CREATE_DOCUMENT, {"path": DOC, "blocks": MODEL_BLOCKS})
    assert status == STATUS_OK
    _, payload = _run(store, TOOL_READ_DOCUMENT, {"path": DOC, "limit": 50})
    texts = [block.get("text") for block in payload["blocks"]]
    assert texts[:2] == ["Quarterly report", "All numbers are in thousands."]
    table = next(b for b in payload["blocks"] if b["type"] == "table")
    assert table["rows"] == [["Name", "1"], ["Bolt", "2.5"]]
    assert {"first", "second", "one", "2", "three"} <= set(texts)


def test_a_block_without_its_field_names_the_expected_shape(store) -> None:
    text = _raw(store, {"path": DOC, "blocks": [{"type": "heading"}]})
    assert '"text"' in text and "heading" in text


def test_unknown_block_keys_are_named(store) -> None:
    blocks = [{"type": "paragraph", "text": "x", "style": "big"}]
    assert "style" in _raw(store, {"path": DOC, "blocks": blocks})


def test_edit_document_blocks_accept_value_too(store) -> None:
    _make_doc(store)
    ops = [{"op": "append", "block": {"type": "heading", "value": "Appendix"}}]
    status, _ = _run(
        store, TOOL_EDIT_DOCUMENT, {"path": DOC, "ops": ops}, _granted(DOC)
    )
    assert status == STATUS_OK
    _, payload = _run(store, TOOL_READ_DOCUMENT, {"path": DOC, "limit": 50})
    assert payload["blocks"][-1]["text"] == "Appendix"
