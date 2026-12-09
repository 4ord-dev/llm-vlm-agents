"""CUPS answers in the system language on macOS: success is the exit code."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

from agent_project.consts import ACTION_PRINT, STATUS_DENIED, STATUS_INVALID, STATUS_OK
from agent_project.printing.printers import parse_default
from agent_project.printing.spool import PrintJob
from agent_project.printing.tools import _send
from agent_project.tools import execute_tool

FIXTURES = Path(__file__).parent / "fixtures" / "print"
SENT_LINES = {
    "uk": (
        "ідентифікатор запиту RICOH_Aficio_MP_161-22 (файлів: 1)",
        "RICOH_Aficio_MP_161-22",
    ),
    "en": ("request id is X-1 (1 file(s))", "X-1"),
    "de": ("Anfrage-ID ist Brother_HL-7 (1 Datei(en))", "Brother_HL-7"),
    "pl": ("identyfikator żądania to Canon_iR-15 (1 plik(ów))", "Canon_iR-15"),
}


def _job(tmp_path: Path, printer: str = "RICOH_Aficio_MP_161") -> PrintJob:
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    return PrintJob("pr-1", "Doc", pdf, None, 1, "A4", printer, source="/data/a.png")


def _fake(tmp_path: Path, monkeypatch, name: str, body: str) -> None:
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    script = folder / name
    script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


@pytest.mark.parametrize("language", SENT_LINES)
def test_zero_exit_is_success_in_any_language(tmp_path, monkeypatch, language) -> None:
    line, expected = SENT_LINES[language]
    _fake(tmp_path, monkeypatch, "lp", f"echo '{line}'")
    job = _job(tmp_path)
    result = _send(job)
    assert result.status == STATUS_OK
    assert json.loads(result.text)["job_id"] == expected
    assert job.sent is True


def test_the_recorded_ukrainian_stdout(tmp_path, monkeypatch) -> None:
    recorded = (FIXTURES / "lp_stdout_uk.txt").read_text(encoding="utf-8").strip()
    _fake(tmp_path, monkeypatch, "lp", f"echo '{recorded}'")
    job = _job(tmp_path)
    assert json.loads(_send(job).text)["job_id"] == "RICOH_Aficio_MP_161-22"


def test_empty_stdout_falls_back_to_the_newest_queue_job(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "true")
    _fake(
        tmp_path,
        monkeypatch,
        "lpstat",
        "echo 'RICOH_Aficio_MP_161-21 owner 1024 Mon'; "
        "echo 'RICOH_Aficio_MP_161-22 owner 1024 Tue'",
    )
    job = _job(tmp_path)
    assert json.loads(_send(job).text)["job_id"] == "RICOH_Aficio_MP_161-22"


def test_empty_stdout_and_no_queue_still_succeeds(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "true")
    _fake(tmp_path, monkeypatch, "lpstat", "true")
    job = _job(tmp_path)
    result = _send(job)
    assert result.status == STATUS_OK and job.sent is True
    assert json.loads(result.text)["job_id"] == ""


def test_nonzero_exit_fails_with_stderr_and_a_stop_sentence(
    tmp_path, monkeypatch
) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'lp: Forbidden' >&2; exit 1")
    job = _job(tmp_path)
    result = _send(job)
    assert result.status == STATUS_INVALID
    assert "Forbidden" in result.text
    assert "Do not try another printer" in result.text
    assert job.sent is False


def test_default_queue_in_ukrainian() -> None:
    text = (FIXTURES / "lpstat_d_uk.txt").read_text(encoding="utf-8")
    assert parse_default(text) == "RICOH_Aficio_MP_161"
    assert parse_default("system default destination: X") == "X"
    assert parse_default("") == ""


def test_failed_print_blocks_a_second_printer_for_the_same_file(
    qapp, fake_cups, checks, store, tmp_path, monkeypatch
) -> None:
    from test_printing import _blank_image

    folder = store.resolve("/data")[1]
    _blank_image(folder / "a.png")
    first = execute_tool(
        store,
        "prepare_print",
        {"source": "/data/a.png", "printer": "RICOH_Aficio_MP_161"},
        policy=checks,
    )
    print_id = json.loads(first.text)["print_id"]
    _fake(tmp_path, monkeypatch, "lp", "echo 'lp: boom' >&2; exit 1")
    from agent_project.confirm import ConfirmationGate

    gate = ConfirmationGate()
    gate.grant(ACTION_PRINT, f"print:{print_id}")
    failed = execute_tool(
        store, "print_document", {"print_id": print_id}, policy=checks, gate=gate
    )
    assert failed.status == STATUS_INVALID
    second = execute_tool(
        store,
        "prepare_print",
        {"source": "/data/a.png", "printer": "Canon_iR"},
        policy=checks,
    )
    assert second.status == STATUS_DENIED
    assert "another printer" in second.text


def test_two_identical_prepares_give_one_print_id(
    qapp, fake_cups, checks, store
) -> None:
    from test_printing import _blank_image

    _blank_image(store.resolve("/data")[1] / "a.png")
    args = {"source": "/data/a.png", "printer": "RICOH_Aficio_MP_161"}
    ids = {
        json.loads(execute_tool(store, "prepare_print", args, policy=checks).text)[
            "print_id"
        ]
        for _ in range(2)
    }
    assert len(ids) == 1
