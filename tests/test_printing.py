"""Printing: queues, rendering, the owner's grant, fake lp/lpstat on PATH."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_PRINT,
    STATUS_CONFIRMATION_REQUIRED,
    STATUS_DENIED,
    STATUS_OK,
)
from agent_project.policy import PolicyState
from agent_project.printing import printers as printers_module
from agent_project.printing.context import PrintContext
from agent_project.printing.render import (
    render_image,
    render_table,
    render_text,
    table_html,
)
from agent_project.printing.spool import PrintSpool
from agent_project.tools import execute_tool

LPSTAT = """#!/bin/sh
if [ "$LC_ALL" = "C" ]; then
  case "$*" in
    "-e") printf 'Canon_iR\\nRICOH_Aficio_MP_161\\n' ;;
    "-d") echo 'system default destination: RICOH_Aficio_MP_161' ;;
    "-l -p")
      printf 'printer Canon_iR is idle.  enabled since Mon Dec 8\\n'
      printf '\\tDescription: Canon iR-ADV 4725\\n\\tLocation: Floor 2\\n'
      printf 'printer RICOH_Aficio_MP_161 is idle.  enabled since Mon Dec 8\\n'
      printf '\\tDescription: RICOH Aficio MP 161\\n\\tLocation: Front desk\\n' ;;
  esac
else
  echo 'принтер Canon_iR простоює'
fi
"""
LP = """#!/bin/sh
printf '%s\\n' "$@" > "$FAKE_LP_ARGV"
echo 'request id is RICOH_Aficio_MP_161-42 (1 file(s))'
"""


def _blank_image(path: Path) -> None:
    from PySide6.QtGui import QColor, QImage

    image = QImage(60, 40, QImage.Format.Format_RGB32)
    image.fill(QColor("steelblue"))
    image.save(str(path))


@pytest.fixture
def fake_cups(tmp_path: Path, monkeypatch) -> Path:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name, body in (("lpstat", LPSTAT), ("lp", LP)):
        script = bin_dir / name
        script.write_text(body, encoding="utf-8")
        script.chmod(script.stat().st_mode | stat.S_IEXEC)
    argv = tmp_path / "lp-argv.txt"
    monkeypatch.setenv("PATH", f"{bin_dir}{os.pathsep}{os.environ['PATH']}")
    monkeypatch.setenv("FAKE_LP_ARGV", str(argv))
    return argv


@pytest.fixture
def checks(tmp_path: Path) -> PolicyState:
    spool = PrintSpool(tmp_path / "spool")
    spool.root.mkdir()
    return PolicyState(require_inspect=False, printing=PrintContext(spool, "ask"))


def test_printers_are_read_in_the_c_locale(fake_cups) -> None:
    found = printers_module.list_printers()
    assert [item.name for item in found] == ["RICOH_Aficio_MP_161", "Canon_iR"]
    assert found[0].is_default and found[0].display_name == "RICOH Aficio MP 161"
    assert found[1].state == "idle" and found[1].location == "Floor 2"


def test_no_cups_means_an_honest_empty_list(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("PATH", str(tmp_path))
    assert printers_module.list_printers() == []


def test_image_csv_and_markdown_render_to_pdf(qapp, tmp_path) -> None:
    image = tmp_path / "pic.png"
    _blank_image(image)
    out = lambda name: (tmp_path / f"{name}.pdf", tmp_path / f"{name}.png")  # noqa: E731
    shot = render_image(image, *out("img"), "A4", "auto", "fit")
    rows = [["name", "qty"], *[[f"item {i}", str(i)] for i in range(120)]]
    table = render_table(rows, *out("tbl"), "A4", "auto")
    notes = render_text(
        "# Title\n\nbody " * 400, *out("md"), "Letter", "auto", markdown=True
    )
    for result in (shot, table, notes):
        assert result.pdf_path.read_bytes().startswith(b"%PDF")
        assert result.preview_path.is_file() and result.pages >= 1
    assert shot.pages == 1 and table.pages > 1 and notes.pages >= 1
    assert "<th>name</th>" in table_html(rows)


def test_prepare_prints_nothing_then_print_needs_a_grant(
    qapp, fake_cups, checks, store, tmp_path
) -> None:
    _blank_image(store.resolve("/data/inbox.md")[1].parent / "pic.png")
    gate = ConfirmationGate()
    reply = execute_tool(
        store,
        "prepare_print",
        {"source": "/data/pic.png", "copies": 2},
        gate=gate,
        policy=checks,
    )
    data = json.loads(reply.text)
    assert reply.status == STATUS_OK and data["printer"] == "RICOH_Aficio_MP_161"
    assert not fake_cups.exists()
    print_id = data["print_id"]
    blocked = execute_tool(
        store, "print_document", {"print_id": print_id}, gate=gate, policy=checks
    )
    assert blocked.status == STATUS_CONFIRMATION_REQUIRED
    assert blocked.confirm_subject == f"print:{print_id}" and not fake_cups.exists()
    gate.grant(ACTION_PRINT, f"print:{print_id}")
    sent = execute_tool(
        store, "print_document", {"print_id": print_id}, gate=gate, policy=checks
    )
    assert sent.status == STATUS_OK
    assert json.loads(sent.text)["job_id"] == "RICOH_Aficio_MP_161-42"
    argv = fake_cups.read_text().split()
    assert argv[:6] == ["-d", "RICOH_Aficio_MP_161", "-n", "2", "-o", "media=A4"]
    assert "fit-to-page" in argv and argv[-1].endswith(f"{print_id}.pdf")
    again = execute_tool(
        store, "print_document", {"print_id": print_id}, gate=gate, policy=checks
    )
    assert again.status == STATUS_CONFIRMATION_REQUIRED


def test_never_blocks_both_tools(qapp, fake_cups, checks, store) -> None:
    never = PolicyState(
        require_inspect=False, printing=PrintContext(checks.printing.spool, "never")
    )
    for name, args in (
        ("prepare_print", {"text": "hi"}),
        ("print_document", {"print_id": "pr-x"}),
    ):
        reply = execute_tool(store, name, args, policy=never)
        assert reply.status == STATUS_DENIED and "turned off" in reply.text


def test_inline_table_and_unknown_printer(qapp, fake_cups, checks, store) -> None:
    ok = execute_tool(
        store, "prepare_print", {"table": [["a", "b"], ["1", "2"]]}, policy=checks
    )
    assert ok.status == STATUS_OK
    bad = execute_tool(
        store, "prepare_print", {"text": "x", "printer": "Nope"}, policy=checks
    )
    assert "No such printer" in bad.text


def test_csv_with_semicolons_prints_as_a_table(qapp, fake_cups, checks, store) -> None:
    _normalized, data_dir = store.resolve("/data/inbox.md")
    csv_file = data_dir.parent / "sheet.csv"
    csv_file.write_text("\ufeffname;qty\nbolt;5\n", encoding="utf-8")
    reply = execute_tool(
        store, "prepare_print", {"source": "/data/sheet.csv"}, policy=checks
    )
    assert reply.status == STATUS_OK


def test_the_print_code_never_uses_a_shell() -> None:
    root = Path(printers_module.__file__).parent
    for source in root.glob("*.py"):
        assert "shell=True" not in source.read_text(encoding="utf-8"), source.name


def _agent_print(store, checks, ask, tmp_path):
    from agent_project.agent import run_agent
    from agent_project.llm import MockClient

    def reply(calls=None, text=None) -> dict:
        return {
            "text": text,
            "tool_calls": calls or [],
            "usage": {"cost": 0.0},
            "finish_reason": "stop",
        }

    def call(name, arguments) -> dict:
        return {"id": name, "name": name, "arguments": json.dumps(arguments)}

    prepared = execute_tool(
        store,
        "prepare_print",
        {"text": "hello"},
        gate=ConfirmationGate(),
        policy=checks,
    )
    print_id = json.loads(prepared.text)["print_id"]
    client = MockClient(
        [reply([call("print_document", {"print_id": print_id})]), reply(text="ok")]
    )
    run_agent("print", client, store, policy=checks, ask_confirm=ask)
    return print_id


def test_agent_run_prints_only_after_the_owner_says_yes(
    qapp, fake_cups, checks, store, tmp_path
) -> None:
    asked: list[tuple[str, str]] = []

    def yes(tool: str, subject: str) -> bool:
        asked.append((tool, subject))
        return True

    print_id = _agent_print(store, checks, yes, tmp_path)
    assert asked == [("print_document", f"print:{print_id}")]
    assert fake_cups.is_file()


def test_agent_run_does_not_print_when_the_owner_says_no(
    qapp, fake_cups, checks, store, tmp_path
) -> None:
    _agent_print(store, checks, lambda _tool, _subject: False, tmp_path)
    assert not fake_cups.exists()
