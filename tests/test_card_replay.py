"""File and print cards are part of the turn and come back after a restart."""

import json

from PySide6.QtWidgets import QPushButton

from agent_project.agent import AgentResult
from agent_project.consts import PRINT_SUBJECT_PREFIX, STATUS_OK
from agent_project.gui.app import AgenticWindow
from agent_project.gui.chat_view import ChatBubble
from agent_project.gui.file_card import FileCard
from agent_project.gui.print_card import PrintCard
from agent_project.printing.spool import PrintJob, print_spool

_DOCX = "/data/note.docx"
_ANSWER = "Printed nothing."


def _row_index(window, widget) -> int:
    row = widget
    host = window._log._host
    while row.parentWidget() is not host and row.parentWidget() is not None:
        row = row.parentWidget()
    return window._log._layout.indexOf(row)


def test_file_and_cancelled_print_cards_survive_a_restart(
    make_window, tmp_path, monkeypatch
) -> None:
    window = make_window()
    window._show_file_card(
        json.dumps(
            {
                "status": STATUS_OK,
                "file_kind": "docx",
                "path": _DOCX,
                "message": "A note",
            }
        )
    )
    job = PrintJob(
        print_id="print-replay",
        title="Note",
        pdf_path=tmp_path / "note.pdf",
        preview_path=None,
        pages=1,
        paper="A4",
        printer="Queue",
        printer_name="Queue display",
    )
    print_spool().add(job)
    window._show_print_card(PRINT_SUBJECT_PREFIX + job.print_id)
    live = window._print_cards[job.print_id]
    live.cancel()
    window._show_answer(AgentResult(_ANSWER, "done", 1, 0.0))
    saved_status = live.status.text()
    session_id = window._chat.session["id"]

    opened: list[str] = []
    monkeypatch.setattr(
        AgenticWindow, "_open_written_file", lambda self, path: opened.append(path)
    )
    again = make_window()
    again._open_chat(session_id)

    files = again._log.findChildren(FileCard)
    prints = again._log.findChildren(PrintCard)
    bubbles = [
        bubble
        for bubble in again._log.findChildren(ChatBubble)
        if bubble._body == _ANSWER
    ]
    assert [card.virtual for card in files] == [_DOCX]
    assert len(prints) == 1
    assert prints[0].status.text() == saved_status
    buttons = prints[0].findChildren(QPushButton)
    assert buttons
    assert all(not button.isEnabled() for button in buttons)
    assert (
        _row_index(again, files[0])
        < _row_index(again, prints[0])
        < _row_index(again, bubbles[0])
    )
    files[0].open_button.click()
    assert opened == [_DOCX]
