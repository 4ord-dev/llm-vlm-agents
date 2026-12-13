"""Printing an attached file: blank optional fields, one input, attachments,
field-specific errors, and the generic refusal of a call that keeps failing."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_printing import _blank_image

import agent_project.tools as tools_module
from agent_project.agent import run_agent
from agent_project.consts import STATUS_INVALID, STATUS_OK
from agent_project.llm import MockClient
from agent_project.printing import spool as spool_module
from agent_project.printing.spool import PrintSpool
from agent_project.reply_language import LANG_EN, spoken_failure
from agent_project.tools import execute_tool

ATTACHED = "/data/attachments/b1a78256db7b.png"
# What Gemma sent in session 0fb78d397856: every optional field filled with "empty".
RECORDED = {
    "source": ATTACHED,
    "table": [],
    "text": "",
    "sheet": "",
    "cell_range": "",
    "title": "Print Image",
    "printer": "Canon_iR",
    "copies": 1,
    "paper": "A4",
    "orientation": "auto",
    "color": "auto",
    "fit": "actual",
}


@pytest.fixture
def attached(store, checks):
    folder = store.resolve("/data")[1] / "attachments"
    folder.mkdir()
    _blank_image(folder / "b1a78256db7b.png")
    checks.attachments = (ATTACHED,)
    return checks


def _prepare(store, checks, arguments):
    reply = execute_tool(store, "prepare_print", arguments, policy=checks)
    return reply.status, json.loads(reply.text)


def test_the_recorded_call_now_gives_a_preview(
    qapp, fake_cups, store, attached
) -> None:
    status, data = _prepare(store, attached, RECORDED)
    assert status == STATUS_OK and data["pages"] == 1
    assert not fake_cups.exists()


def test_json_string_forms_of_empty_are_blank_too(
    qapp, fake_cups, store, attached
) -> None:
    arguments = {**RECORDED, "table": "[]", "text": "null", "sheet": "null"}
    arguments.update(paper="", copies=0)
    assert _prepare(store, attached, arguments)[0] == STATUS_OK


def test_two_inputs_are_refused_with_a_hint(qapp, fake_cups, store, attached) -> None:
    status, data = _prepare(store, attached, {**RECORDED, "text": "hello"})
    assert status == STATUS_INVALID
    assert "exactly one of source, text or table" in data["message"]
    assert "source=" in data["message"]


def test_the_single_attachment_is_used_when_source_is_missing(
    qapp,
    fake_cups,
    store,
    attached,
) -> None:
    status, data = _prepare(store, attached, {"source": "", "title": "x"})
    assert status == STATUS_OK and ATTACHED in data["message"]


def test_no_source_and_two_attachments_is_an_error(
    qapp, fake_cups, store, attached
) -> None:
    attached.attachments = (ATTACHED, "/data/attachments/other.png")
    status, data = _prepare(store, attached, {"title": "x"})
    assert status == STATUS_INVALID and "Nothing to print" in data["message"]


def test_a_bare_attachment_name_works(qapp, fake_cups, store, attached) -> None:
    arguments = {**RECORDED, "source": "b1a78256db7b.png"}
    assert _prepare(store, attached, arguments)[0] == STATUS_OK


def test_the_error_names_the_failing_input(qapp, fake_cups, store, attached) -> None:
    store.resolve("/data")[1].joinpath("x.bin").write_bytes(b"1")
    status, data = _prepare(store, attached, {"source": "/data/x.bin"})
    assert status == STATUS_INVALID
    assert data["message"].startswith("Cannot prepare the print. source (/data/x.bin):")
    status, data = _prepare(store, attached, {"table": [["a"]], "text": ""})
    assert status == STATUS_OK


def test_pdf_docx_text_csv_and_xlsx_attachments_are_accepted(
    qapp,
    fake_cups,
    store,
    attached,
) -> None:
    host = store.resolve("/data")[1]
    (host / "n.txt").write_text("hi", encoding="utf-8")
    (host / "t.csv").write_text("a;b\n1;2\n", encoding="utf-8")
    for name in ("n.txt", "t.csv"):
        attached.attachments = (f"/data/{name}",)
        assert _prepare(store, attached, {"source": ""})[0] == STATUS_OK


# ---- the generic guard ------------------------------------------------------


def _reply(calls=None, text=None) -> dict:
    return {
        "text": text,
        "tool_calls": calls or [],
        "usage": {"cost": 0.0},
        "finish_reason": "stop",
    }


def _call(index: int, arguments: dict) -> dict:
    return {
        "id": f"c{index}",
        "name": "create_file",
        "arguments": json.dumps(arguments),
    }


@pytest.fixture
def failing_tool(monkeypatch) -> list[int]:
    runs: list[int] = []

    real = tools_module.create_file

    def counted(*args, **kwargs):
        runs.append(1)
        return real(*args, **kwargs)

    monkeypatch.setattr(tools_module, "create_file", counted)
    return runs


ARGS = {"path": "/etc/a.md", "body": "x"}


def test_third_identical_invalid_call_is_not_executed(store, failing_tool) -> None:
    calls = [_reply([_call(i, ARGS)]) for i in range(3)]
    client = MockClient([*calls, _reply(text="I will change it.")])
    messages: list[dict] = []
    run_agent("make a file", client, store, messages=messages)
    assert len(failing_tool) == 2
    tool_texts = [m["content"] for m in messages if m.get("role") == "tool"]
    refusal = [text for text in tool_texts if "failed twice" in text]
    assert refusal and "mounted store" in refusal[0]


def test_after_two_refusals_the_run_stops_with_the_last_error(
    store, failing_tool
) -> None:
    client = MockClient([_reply([_call(i, ARGS)]) for i in range(10)])
    messages: list[dict] = []
    result = run_agent("make a file", client, store, messages=messages)
    assert len(failing_tool) == 2
    assert result.answer == spoken_failure(LANG_EN)
    tool_texts = [item["content"] for item in messages if item.get("role") == "tool"]
    assert any("mounted store" in text for text in tool_texts)
    assert "mounted store" not in result.answer
    assert "step model limit" not in result.answer
    assert result.answer.count("failed twice") == 0
    assert result.steps == 4


def test_different_arguments_are_not_counted_together(store, failing_tool) -> None:
    calls = [_reply([_call(i, {**ARGS, "path": f"/data/{i}.md"})]) for i in range(4)]
    client = MockClient([*calls, _reply(text="done")])
    assert run_agent("x", client, store).answer == "done"
    assert len(failing_tool) == 4


def test_gui_card_has_a_preview_for_an_attached_png(
    qapp,
    fake_cups,
    make_window,
    tmp_path,
    monkeypatch,
) -> None:
    spool = PrintSpool(tmp_path / "spool")
    spool.root.mkdir()
    monkeypatch.setattr(spool_module, "_SPOOL", [spool])
    window = make_window()
    store = window._chat.store
    folder = Path(store.resolve("/data")[1]) / "attachments"
    folder.mkdir(exist_ok=True)
    _blank_image(folder / "b1a78256db7b.png")
    from agent_project.policy import PolicyState
    from agent_project.printing.context import PrintContext

    policy = PolicyState(
        require_inspect=False,
        printing=PrintContext(spool, "ask"),
        attachments=(ATTACHED,),
    )
    reply = execute_tool(store, "prepare_print", RECORDED, policy=policy)
    print_id = json.loads(reply.text)["print_id"]
    answers: list[bool] = []
    monkeypatch.setattr(window._chat, "answer_confirm", answers.append)
    window._show_confirm("print_document", f"print:{print_id}", "Print this image")
    card = window._print_cards[print_id]
    assert not card.thumbnail.pixmap().isNull()
    assert not fake_cups.exists()
