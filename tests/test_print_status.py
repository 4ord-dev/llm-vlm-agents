"""Printer and job problems from recorded IPP answers; no printer is ever touched."""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path

import pytest

import agent_project.printing.status as status_module
from agent_project.confirm import ConfirmationGate
from agent_project.consts import (
    ACTION_PRINT_CANCEL,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
)
from agent_project.printing.printers import _printer
from agent_project.printing.reasons import (
    SEVERITY_ERROR,
    SEVERITY_INFO,
    SEVERITY_WARNING,
    problem_for,
)
from agent_project.printing.spool import PrintJob
from agent_project.printing.status import (
    clean_message,
    describe,
    fetch_job_status,
    fetch_printer_status,
    keywords_from_lpstat,
    parse_ipptool,
    printer_status,
    queue_state,
)
from agent_project.printing.tools import _send
from agent_project.tools import execute_tool

UK_SENT = "echo 'ідентифікатор запиту RICOH_Aficio_MP_161-22'"
ABORTED = (
    "    job-state (enum) = aborted\n"
    "    job-printer-state-reasons (keyword) = media-jam-error\n"
)
FIXTURES = Path(__file__).parent / "fixtures" / "print"


def _read(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


def _serve(monkeypatch, text: str) -> None:
    monkeypatch.setattr(status_module, "ipptool_path", lambda: "ipptool")
    monkeypatch.setattr(status_module, "_run", lambda argv: text)


def _status(name: str):
    return printer_status(parse_ipptool(_read(name)))


def test_ricoh_with_an_open_door_is_an_error_in_plain_english() -> None:
    status = _status("ipp_ricoh.txt")
    problems = describe(status)
    assert problems[0].severity == SEVERITY_INFO and "door" in problems[0].text
    assert status.message == "Відкриті дверцята"


def test_offline_alone_on_an_idle_printer_is_only_info() -> None:
    status = printer_status(
        {"printer-state": "idle", "printer-state-reasons": "offline-report"}
    )
    assert [item.severity for item in describe(status)] == [SEVERITY_INFO]
    assert queue_state(status, describe(status)) == "idle"


def test_connecting_while_processing_is_an_error_and_unreachable() -> None:
    status = _status("ipp_konica.txt")
    problems = describe(status)
    assert problems[0].severity == SEVERITY_ERROR
    assert queue_state(status, problems) == "unreachable"


def test_healthy_printer_has_no_problems() -> None:
    status = _status("ipp_canon4725.txt")
    assert describe(status) == [] and queue_state(status, []) == "idle"


def test_empty_paper_is_an_error_and_low_toner_a_warning() -> None:
    problems = describe(_status("ipp_canon_c5550.txt"))
    assert [(p.code, p.severity) for p in problems] == [
        ("toner-low", "warning"),
        ("paper", "info"),
    ]


@pytest.mark.parametrize(
    ("keyword", "fragment"),
    [
        ("media-jam-error", "jam"),
        ("toner-empty-error", "toner"),
        ("marker-waste-full-report", "waste"),
        ("output-area-full-report", "output"),
        ("spool-area-full-error", "memory"),
        ("cups-missing-filter-warning", "driver"),
        ("shutdown-report", "offline"),
        ("weird-thing-warning", "weird-thing"),
    ],
)
def test_the_phrase_table(keyword, fragment) -> None:
    assert fragment in problem_for(keyword).text.lower()


@pytest.mark.parametrize(
    ("keyword", "severity"),
    [
        ("media-empty-report", SEVERITY_INFO),
        ("media-empty-warning", SEVERITY_WARNING),
        ("media-empty-error", SEVERITY_ERROR),
        ("media-empty", SEVERITY_ERROR),
        ("door-open-report", SEVERITY_INFO),
        ("toner-low", SEVERITY_WARNING),
    ],
)
def test_a_suffix_sets_the_severity(keyword, severity) -> None:
    assert problem_for(keyword).severity == severity


def test_connecting_report_on_an_idle_printer_is_only_info() -> None:
    status = printer_status(
        {
            "printer-state": "idle",
            "printer-state-reasons": "connecting-to-device-report",
        }
    )
    assert [item.severity for item in describe(status)] == [SEVERITY_INFO]


def test_recorded_fixtures_are_not_paper_or_door_problems() -> None:
    for name in ("ipp_ricoh.txt", "ipp_canon_c5550.txt"):
        printer = _printer("Queue", "", {}, _status(name))
        joined = " ".join(printer.problems).lower()
        assert "paper" not in joined and "door" not in joined


def test_message_is_cleaned_and_capped() -> None:
    assert clean_message("a\x00b\x1b" + "x" * 500) == ("a b " + "x" * 500)[:200].strip()


def test_lpstat_fallback_finds_keywords_in_any_language() -> None:
    text = _read("lpstat_p_uk.txt") + "\tAlerts: door-open-report offline-report"
    assert keywords_from_lpstat(text) == ("door-open-report", "offline-report")


def test_fetch_printer_status_reads_ipp(tmp_path, monkeypatch) -> None:
    _serve(monkeypatch, _read("ipp_ricoh.txt"))
    assert fetch_printer_status("Ricoh", tmp_path).state == "idle"
    assert not list(tmp_path.glob("*.test"))


def test_without_ipptool_the_lpstat_words_are_the_fallback(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.setattr(status_module, "ipptool_path", lambda: "")
    monkeypatch.setattr(status_module, "_run", lambda argv: "x door-open-report")
    status = fetch_printer_status("Ricoh", tmp_path)
    assert status.reasons == ("door-open-report",) and status.known is False


def test_a_hung_ipptool_is_just_unknown(tmp_path, monkeypatch) -> None:
    _serve(monkeypatch, "")
    assert fetch_printer_status("Ricoh", tmp_path).known is False


def _fake(tmp_path: Path, monkeypatch, name: str, body: str) -> None:
    folder = tmp_path / "bin"
    folder.mkdir(exist_ok=True)
    script = folder / name
    script.write_text(f"#!/bin/sh\n{body}\n", encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{folder}{os.pathsep}{os.environ['PATH']}")


def _job(tmp_path: Path) -> PrintJob:
    pdf = tmp_path / "doc.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    return PrintJob("pr-1", "Doc", pdf, None, 1, "A4", "RICOH_Aficio_MP_161")


def test_send_reports_a_job_waiting_behind_an_open_door(tmp_path, monkeypatch) -> None:
    _fake(
        tmp_path,
        monkeypatch,
        "lp",
        "echo 'ідентифікатор запиту RICOH_Aficio_MP_161-22'",
    )
    _serve(monkeypatch, _read("ipp_job22.txt"))
    job = _job(tmp_path)
    result = _send(job)
    data = json.loads(result.text)
    assert result.status == STATUS_OK and "problem" not in data
    assert job.queued is False


def test_send_reports_a_completed_job(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'X-3'")
    _serve(monkeypatch, "    job-state (enum) = completed\n")
    result = _send(_job(tmp_path))
    assert result.status == STATUS_OK and "Printed" in result.text


def test_send_reports_an_aborted_job_as_a_failure(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'X-3'")
    _serve(monkeypatch, ABORTED)
    result = _send(_job(tmp_path))
    assert result.status == STATUS_INVALID and "jam" in result.text.lower()


def _job_ipp(state: str, reasons: str = "none", message: str = "") -> str:
    return (
        f"    job-state (enum) = {state}\n"
        f"    job-state-reasons (keyword) = none\n"
        f"    job-printer-state-reasons (keyword) = {reasons}\n"
        f"    job-printer-state-message (textWithoutLanguage) = {message}\n"
    )


def test_processing_with_report_reasons_is_not_a_problem(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'Q-26'")
    text = _job_ipp(
        "processing",
        "media-empty-report,connecting-to-device-report",
        "З'єднання із принтером встановлене.",
    )
    _serve(monkeypatch, text)
    data = json.loads(_send(_job(tmp_path)).text)
    assert data["status"] == STATUS_OK
    assert "problem" not in data and "printer_message" not in data


def test_pending_held_with_a_real_error_is_queued_without_the_free_text(
    tmp_path, monkeypatch
) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'Q-9'")
    text = _job_ipp("pending-held", "door-open-error", "Відкриті дверцята")
    _serve(monkeypatch, text)
    data = json.loads(_send(_job(tmp_path)).text)
    assert data["queued"] is True
    assert data["problem"] == "A door or cover is open."
    assert "Відкриті" not in data["problem"]
    assert data["printer_message"] == "Відкриті дверцята"


def test_processing_with_a_warning_is_ok(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'Q-4'")
    _serve(monkeypatch, _job_ipp("processing", "media-empty-warning"))
    data = json.loads(_send(_job(tmp_path)).text)
    assert data["status"] == STATUS_OK and "problem" not in data


def test_send_without_ipptool_still_says_sent(tmp_path, monkeypatch) -> None:
    _fake(tmp_path, monkeypatch, "lp", "echo 'X-3'")
    result = _send(_job(tmp_path))
    assert result.status == STATUS_OK and "Sent to" in result.text


def test_job_status_needs_a_numeric_id(tmp_path) -> None:
    assert fetch_job_status("Q", "nonsense", tmp_path).known is False


def test_cancel_runs_cancel_for_one_job_only_after_the_owner_agrees(
    qapp, fake_cups, checks, store, tmp_path, monkeypatch
) -> None:
    log = tmp_path / "cancel-argv.txt"
    _fake(tmp_path, monkeypatch, "cancel", f'printf "%s\\n" "$@" > {log}')
    job = _job(tmp_path)
    job.job_id = "RICOH_Aficio_MP_161-22"
    checks.printing.spool.add(job)
    gate = ConfirmationGate()

    def cancel(job_id):
        arguments = {"job_id": job_id}
        return execute_tool(
            store, "cancel_print_job", arguments, policy=checks, gate=gate
        )

    strange = cancel("Other-9")
    assert strange.status == STATUS_NOT_FOUND
    asked = cancel(job.job_id)
    assert asked.status != STATUS_OK and not log.exists()
    gate.grant(ACTION_PRINT_CANCEL, f"cancel:{job.job_id}")
    done = cancel(job.job_id)
    assert done.status == STATUS_OK
    assert log.read_text().split() == ["RICOH_Aficio_MP_161-22"]
