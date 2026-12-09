"""The print card: options, a single decision, countdown, and the window flow."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QImage
from PySide6.QtTest import QTest

from agent_project.gui.print_card import PrintCard
from agent_project.printing import spool as spool_module
from agent_project.printing.printers import Printer
from agent_project.printing.spool import PrintJob, PrintSpool

_PRINTERS = [
    Printer("RICOH_Aficio_MP_161", "RICOH Aficio MP 161", True, "idle", ""),
    Printer("Canon_iR", "Canon iR-ADV 4725", False, "idle", "Floor 2"),
]
_COUNTDOWN_S = 3
CANCEL_WAIT_STEPS = 100
CANCEL_WAIT_MS = 50


def _job(tmp_path: Path) -> PrintJob:
    preview = tmp_path / "p.png"
    image = QImage(80, 100, QImage.Format.Format_RGB32)
    image.fill(QColor("white"))
    image.save(str(preview))
    return PrintJob(
        "pr-1", "Report", tmp_path / "p.pdf", preview, 3, "A4", "RICOH_Aficio_MP_161"
    )


def test_allow_applies_the_options_once(qapp, tmp_path) -> None:
    job = _job(tmp_path)
    card = PrintCard(job, _PRINTERS)
    answers: list[bool] = []
    card.decided.connect(answers.append)
    assert card.printer_box.currentData() == "RICOH_Aficio_MP_161"
    assert card.pages_label.text() == "3 page(s)"
    card.printer_box.setCurrentIndex(1)
    card.copies_box.setValue(4)
    card.paper_box.setCurrentText("A3")
    card.allow()
    card.allow()
    card.cancel()
    assert answers == [True]
    assert (job.printer, job.copies, job.paper) == ("Canon_iR", 4, "A3")
    card.show_result(
        {"message": "Sent to Canon_iR \u00b7 job 7", "job_id": "Canon_iR-7"}
    )
    assert card.status.text().startswith("\u2713 Sent to")


def test_cancel_sends_nothing_and_locks_the_card(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    answers: list[bool] = []
    card.decided.connect(answers.append)
    card.cancel()
    assert answers == [False] and not card.allow_button.isEnabled()


def test_countdown_allows_unless_cancelled(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    answers: list[bool] = []
    card.decided.connect(answers.append)
    card.start_countdown(_COUNTDOWN_S)
    for _ in range(_COUNTDOWN_S):
        card._tick()
    assert answers == [True]
    other = PrintCard(_job(tmp_path), _PRINTERS)
    seen: list[bool] = []
    other.decided.connect(seen.append)
    other.start_countdown(_COUNTDOWN_S)
    other.cancel()
    other._tick()
    assert seen == [False]


def test_window_shows_the_card_and_answers_the_agent(
    make_window, tmp_path, monkeypatch
) -> None:
    spool = PrintSpool(tmp_path / "spool")
    job = _job(tmp_path)
    spool.add(job)
    monkeypatch.setattr(spool_module, "_SPOOL", [spool])
    monkeypatch.setattr("agent_project.gui.app.list_printers", lambda: _PRINTERS)
    window = make_window()
    answers: list[bool] = []
    monkeypatch.setattr(window._chat, "answer_confirm", answers.append)
    window._show_confirm("print_document", "print:pr-1", "print it")
    card = window._print_cards["pr-1"]
    card.allow()
    assert answers == [True]
    window._show_tool(
        "print_document",
        '{"print_id": "pr-1"}',
        '{"status": "ok", "message": "Sent to X \\u00b7 job 9"}',
    )
    assert card.status.text().startswith("\u2713 Sent to")


def test_print_permission_round_trips_through_settings(make_window) -> None:
    from agent_project.gui.settings_dialog import SettingsDialog
    from agent_project.settings import copy_settings

    window = make_window()
    dialog = SettingsDialog(window._chat.settings)
    page = dialog.devices_page
    assert page.print_permission.currentData() == "ask"
    page.print_permission.setCurrentIndex(page.print_permission.findData("never"))
    saved = copy_settings(window._chat.settings)
    page.read_into(saved)
    assert saved.print_permission == "never"


def test_a_stuck_job_shows_the_problem_and_a_cancel_button(
    qapp, tmp_path, monkeypatch
) -> None:
    import os
    import stat

    log = tmp_path / "cancelled.txt"
    script = tmp_path / "cancel"
    script.write_text(f'#!/bin/sh\necho "$@" > {log}\n', encoding="utf-8")
    script.chmod(script.stat().st_mode | stat.S_IEXEC)
    monkeypatch.setenv("PATH", f"{tmp_path}{os.pathsep}{os.environ['PATH']}")
    job = _job(tmp_path)
    job.job_id = "RICOH_Aficio_MP_161-22"
    card = PrintCard(job, _PRINTERS)
    card.show_result(
        {
            "message": "Sent",
            "job_id": job.job_id,
            "queued": True,
            "problem": "A door or cover is open.",
        }
    )
    assert card.status.text() == "\u2715 Print failed: A door or cover is open."
    assert card.status.property("tone") == "error"
    assert card.problem_label.isHidden()
    assert not card.cancel_job_button.isHidden()
    done: list[str] = []
    card.job_cancel_finished.connect(done.append)
    card.cancel_job_button.click()
    for _ in range(CANCEL_WAIT_STEPS):
        if done:
            break
        QTest.qWait(CANCEL_WAIT_MS)
    assert done
    assert log.read_text().strip() == "RICOH_Aficio_MP_161-22"
    assert card.problem_label.isHidden() and "Cancelled" in card.status.text()


def test_an_expired_card_ignores_allow_and_cancel(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    answers: list[bool] = []
    card.decided.connect(answers.append)
    card.expire("No longer waiting for an answer.")
    card.allow()
    card.cancel()
    assert answers == []
    assert card.status.text() == "No longer waiting for an answer."


def test_a_decided_card_keeps_its_status(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.cancel()
    kept = card.status.text()
    card.expire("No longer waiting for an answer.")
    assert card.status.text() == kept


def test_finishing_a_run_expires_an_open_card(make_window, tmp_path) -> None:
    window = make_window()
    job = _job(tmp_path)
    card = PrintCard(job, _PRINTERS)
    window._print_cards[job.print_id] = card
    window._finish_run(0)
    assert card.status.text() == "No longer waiting for an answer."


def test_a_cancelled_job_is_one_note_for_the_agent(make_window, tmp_path) -> None:
    window = make_window()
    job = _job(tmp_path)
    job.job_id = "Q-1"
    job.printer_name = "Canon"
    card = PrintCard(job, _PRINTERS)
    window._remember_print_cancel(card, "Cancelled job Q-1.")
    window._remember_print_cancel(card, "Could not cancel job Q-1.")
    assert window._chat.owner_notes == [
        "[Owner action: cancelled print job Q-1 on Canon.]"
    ]


def test_a_plain_send_has_no_red_text(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.show_result({"message": "Sent to X", "job_id": "X-1"})
    assert card.problem_label.isHidden()
    assert card.says_label.isHidden()


def test_the_printer_message_is_muted_and_kept_out_of_the_red_text(
    qapp, tmp_path
) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.show_result(
        {
            "problem": "A door or cover is open.",
            "printer_message": "З'єднання",
            "queued": True,
            "job_id": "Q-1",
        }
    )
    assert card.problem_label.isHidden()
    assert "З'єднання" not in card.status.text()
    assert card.says_label.text() == "З'єднання"
    assert card.says_label.objectName() == "hint"
    assert not card.says_label.isHidden()


def test_the_decision_buttons_disappear_after_every_decision(qapp, tmp_path) -> None:
    allowed = PrintCard(_job(tmp_path), _PRINTERS)
    allowed.allow()
    cancelled = PrintCard(_job(tmp_path), _PRINTERS)
    cancelled.cancel()
    expired = PrintCard(_job(tmp_path), _PRINTERS)
    expired.expire("No longer waiting for an answer.")
    waiting = PrintCard(_job(tmp_path), _PRINTERS)
    for card in (allowed, cancelled, expired):
        assert card.allow_button.isHidden() and card.cancel_button.isHidden()
        assert not card.allow_button.isVisible()
        assert not card.cancel_button.isVisible()
    assert not waiting.allow_button.isHidden()
    assert not waiting.cancel_button.isHidden()


def test_a_decided_card_still_shows_its_printer_and_ignores_clicks(
    qapp, tmp_path
) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.printer_box.setCurrentIndex(1)
    shown = card.printer_box.currentText()
    card.allow()
    assert card.printer_box.currentText() == shown
    for box in (card.printer_box, card.paper_box, card.copies_box):
        assert box.isEnabled()
        assert box.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        assert box.property("locked") is True
    QTest.mouseClick(card.printer_box, Qt.MouseButton.LeftButton)
    assert card.printer_box.currentText() == shown


def test_a_restored_card_without_printers_shows_the_printer_name(
    qapp, tmp_path
) -> None:
    job = _job(tmp_path)
    job.printer_name = "RICOH Aficio MP 161"
    card = PrintCard(job, [])
    assert card.printer_box.currentText() == "RICOH Aficio MP 161"
    assert card.printer_box.currentData() == job.printer


_LONG = (
    "Sent to RICOH Aficio MP 161 (job RICOH-29). Approved on the card: x, 1 copy, A4."
)


def test_a_sent_job_is_one_short_green_line_without_the_job_id(qapp, tmp_path) -> None:
    from PySide6.QtWidgets import QLabel

    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.show_result(
        {
            "status": "ok",
            "queued": True,
            "printer_name": "RICOH Aficio MP 161",
            "copies": 1,
            "paper": "A4",
            "message": _LONG,
            "job_id": "X-29",
        }
    )
    assert card.status.text() == "\u2713 Sent to RICOH Aficio MP 161 \u00b7 1 copy, A4"
    assert card.status.property("tone") == "ok"
    texts = " ".join(label.text() for label in card.findChildren(QLabel))
    assert "X-29" not in texts and "Approved on the card" not in texts
    assert not card.cancel_job_button.isHidden()


def test_a_failure_is_one_short_red_line(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.show_result(
        {"status": "invalid", "message": "Printer is offline. " + "x" * 300}
    )
    assert card.status.text() == "\u2715 Print failed: Printer is offline."
    assert card.status.property("tone") == "error"


def test_a_replayed_card_keeps_the_status_text_and_tone(qapp, tmp_path) -> None:
    card = PrintCard(_job(tmp_path), _PRINTERS)
    card.expire("\u2713 Sent to X \u00b7 1 copy, A4", "ok")
    assert card.status.property("tone") == "ok"
    assert card.status.text().startswith("\u2713 Sent")
