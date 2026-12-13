"""Unsaved buffers stay put, and a drop copies the edited text."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_project.devices.backends.mock import MockBackend
from agent_project.devices.constants import MOCK_CODE
from agent_project.devices.hub import DeviceHub
from agent_project.files.unsaved import UnsavedFiles, attach_for_chat
from agent_project.files.viewer import MODE_EDITING, MODE_READING
from agent_project.scope import RuntimeScope

PHONE = "dev-1"
HOME_NOTE = "/device/dev-1/home/note.txt"
ALPHA = "/data/a.md"
BETA = "/data/b.md"
GAMMA = "/data/c.md"
MTIME_LATER = 1
ONE_READ = 1


@pytest.fixture
def hub(tmp_path: Path):
    backend = MockBackend()
    made = DeviceHub(backend, tmp_path / "devices.json")
    made.backend = backend
    yield made
    made.close()


def test_opening_another_file_keeps_the_modified_buffer() -> None:
    files = UnsavedFiles()
    files.remember(ALPHA, "A\n", "hash-a", None, MODE_READING)
    files.update(ALPHA, "A!\n", MODE_EDITING)
    files.remember(BETA, "B\n", "hash-b", None)
    again = files.remember(ALPHA, "from disk\n", "other", MTIME_LATER)
    assert files.unsaved() == [ALPHA]
    assert again.current == "A!\n"
    assert again.loaded == "A\n"
    assert again.mode == MODE_EDITING
    assert files.get(BETA) is not None
    assert BETA not in files.unsaved()


def test_save_and_revert_leave_the_unsaved_list() -> None:
    files = UnsavedFiles()
    files.remember(ALPHA, "A\n", "hash-a", None)
    files.update(ALPHA, "A!\n", MODE_EDITING)
    files.note_saved(ALPHA, "hash-new", None)
    assert files.unsaved() == []
    saved = files.get(ALPHA)
    assert saved is not None
    assert saved.loaded == "A!\n"
    files.update(ALPHA, "A?\n", MODE_EDITING)
    assert files.unsaved() == [ALPHA]
    assert files.revert(ALPHA) == "A!\n"
    assert files.unsaved() == []
    restored = files.get(ALPHA)
    assert restored is not None
    assert restored.current == "A!\n"


def test_reorder_stays_when_one_file_is_saved() -> None:
    files = UnsavedFiles()
    for virtual, text in ((ALPHA, "A"), (BETA, "B"), (GAMMA, "C")):
        files.remember(virtual, text, virtual, None)
        files.update(virtual, text + "!", MODE_EDITING)
    files.reorder([GAMMA, ALPHA, BETA])
    assert files.unsaved() == [GAMMA, ALPHA, BETA]
    files.note_saved(BETA, "hash-b", None)
    assert files.unsaved() == [GAMMA, ALPHA]


def test_edited_text_is_attached_and_a_remote_file_is_read(
    tmp_path: Path, hub: DeviceHub
) -> None:
    scope = RuntimeScope(
        title="t",
        is_workspace=False,
        workspace_name="",
        workspace_dir=None,
        config_root=tmp_path,
        management_root=tmp_path,
    )
    store = scope.store()
    _virtual, host = store.resolve(ALPHA)
    host.write_text("old\n", encoding="utf-8")
    files = UnsavedFiles()
    files.remember(ALPHA, "old\n", "hash-a", None)
    files.update(ALPHA, "new\n", MODE_EDITING)
    copied = attach_for_chat(scope, store, None, files, ALPHA)
    assert store.resolve(copied)[1].read_text(encoding="utf-8") == "new\n"
    assert host.read_text(encoding="utf-8") == "old\n"
    hub.discover(1)
    hub.pair(PHONE, MOCK_CODE)
    hub.connect(PHONE)
    before = _reads(hub)
    remote = attach_for_chat(scope, store, hub, files, HOME_NOTE)
    assert _reads(hub) == before + ONE_READ
    text = store.resolve(remote)[1].read_text(encoding="utf-8")
    assert text == "hello from the phone"


def _reads(hub: DeviceHub) -> int:
    return sum(1 for item in hub.backend.delivered if item[1] == "read_file")
