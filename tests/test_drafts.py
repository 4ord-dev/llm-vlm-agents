"""Per-chat composer drafts: text and attachments follow the chat, survive restarts."""

import json
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from agent_project.consts import GUI_DRAFT_SAVE_MS  # noqa: E402
from agent_project.session import (  # noqa: E402
    chat_has_content,
    empty_session,
    load_chat,
    save_chat,
    sessions_dir,
)

CHIP_PATH = "/corpus/missing.md"


def test_draft_only_chat_is_kept_and_roundtrips(tmp_path) -> None:
    session = empty_session()
    assert not chat_has_content(session)
    session["draft"] = {"text": "half a thought", "attachments": ["/a.png"]}
    assert chat_has_content(session)
    save_chat(session, tmp_path)
    loaded = load_chat(session["id"], tmp_path)
    assert loaded["draft"] == {"text": "half a thought", "attachments": ["/a.png"]}
    payload = json.loads((sessions_dir(tmp_path) / f"{session['id']}.json").read_text())
    assert set(payload["draft"]) == {"text", "attachments"}


def test_old_chat_files_without_a_draft_load_cleanly(tmp_path) -> None:
    session = empty_session()
    session["turns"] = [{"goal": "hello", "answer": "hi"}]
    save_chat(session, tmp_path)
    path = sessions_dir(tmp_path) / f"{session['id']}.json"
    payload = json.loads(path.read_text())
    del payload["draft"]
    path.write_text(json.dumps(payload))
    assert load_chat(session["id"], tmp_path)["draft"] == {
        "text": "",
        "attachments": [],
    }


def test_switching_chats_keeps_each_draft(make_window, qapp) -> None:
    window = make_window()
    window._prompt.setPlainText("question for A")
    window._chat.session["turns"] = [{"goal": "x", "answer": "y"}]
    first = window._current_id()
    window._new_chat()
    assert window._prompt.toPlainText() == ""
    window._prompt.setPlainText("question for B")
    window._open_chat(first)
    assert window._prompt.toPlainText() == "question for A"
    assert window._prompt.textCursor().atEnd()


def test_restart_restores_the_draft(make_window, qapp) -> None:
    window = make_window()
    window._prompt.setPlainText("keep me")
    chat_id = window._current_id()
    window._save_chat_with_draft()
    again = make_window()
    again._open_chat(chat_id)
    assert again._prompt.toPlainText() == "keep me"


def test_sending_clears_the_draft(make_window, qapp, monkeypatch) -> None:
    window = make_window()
    monkeypatch.setattr(window, "_start_run", lambda: None)
    window._prompt.setPlainText("send this")
    window._save_chat_with_draft()
    window._send()
    assert window._chat.draft() == {"text": "", "attachments": []}
    assert window._prompt.toPlainText() == ""


def test_missing_attachment_is_dropped_silently(make_window, qapp) -> None:
    window = make_window()
    window._chat.session["draft"] = {"text": "t", "attachments": [CHIP_PATH]}
    window._restore_draft()
    assert window._pending == []
    assert window._prompt.toPlainText() == "t"


def test_typing_saves_the_draft_after_the_debounce(make_window, qapp) -> None:
    window = make_window()
    window._prompt.setPlainText("typed")
    assert window._draft_timer.isActive()
    assert window._draft_timer.interval() == GUI_DRAFT_SAVE_MS
    window._draft_timer.timeout.emit()
    assert (
        load_chat(window._current_id(), window._chat.chats_root)["draft"]["text"]
        == "typed"
    )


def test_clearing_an_empty_chat_draft_removes_its_file(make_window, qapp) -> None:
    window = make_window()
    window._prompt.setPlainText("temp")
    window._save_chat_with_draft()
    chat_id = window._current_id()
    assert load_chat(chat_id, window._chat.chats_root) is not None
    window._prompt.setPlainText("")
    window._save_chat_with_draft()
    assert load_chat(chat_id, window._chat.chats_root) is None


def test_existing_attachments_come_back_as_chips(make_window, qapp, tmp_path) -> None:
    window = make_window()
    host = tmp_path / "note.txt"
    host.write_text("hi", encoding="utf-8")
    monkeypatched = {"/work/note.txt": host}
    window._host_for = monkeypatched.get
    window._pending = ["/work/note.txt"]
    first = window._current_id()
    window._prompt.setPlainText("with file")
    window._new_chat()
    assert window._pending == []
    window._open_chat(first)
    assert window._pending == ["/work/note.txt"]
    assert window._prompt.toPlainText() == "with file"
