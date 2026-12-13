"""A loaded folder drops a file the agent deleted, and hides clutter."""

from agent_project.consts import STATUS_OK, TOOL_CREATE_DOCUMENT
from agent_project.files.tree import FileTree
from agent_project.tools import execute_tool
from agent_project.write_tools import create_file, delete_file, rename_file

_DATA = "/data"
_INBOX = "/data/inbox.md"
_FRESH = "/data/fresh.txt"
_DOC = {
    "path": "/data/draft.docx",
    "blocks": [{"type": "paragraph", "text": "hi"}],
}


def _names(tree: FileTree, folder: str) -> set[str]:
    return {entry.name for entry in tree.loaded(folder)}


def test_a_delete_drops_the_node_from_a_loaded_folder(store, yes_gate) -> None:
    tree = FileTree(store)
    tree.list_children(_DATA)
    assert "inbox.md" in _names(tree, _DATA)
    result = delete_file(store, _INBOX, yes_gate)
    assert result.status == STATUS_OK
    assert "inbox.md" not in _names(tree, _DATA)


def test_an_unloaded_folder_is_not_read_on_refresh(store) -> None:
    tree = FileTree(store)
    diff = tree.refresh(_DATA)
    assert diff.added == ()
    assert diff.removed == ()
    assert tree.loaded(_DATA) == []


def test_create_rename_and_refresh_all_keep_loaded_folders(store) -> None:
    host = store.resolve(_DATA)[1]
    docs = host / "docs"
    docs.mkdir()
    (docs / "a.txt").write_text("a\n", encoding="utf-8")
    tree = FileTree(store)
    tree.list_children(_DATA)
    tree.list_children("/data/docs")
    created = create_file(store, _FRESH, "hello\n")
    assert created.status == STATUS_OK
    assert "fresh.txt" in _names(tree, _DATA)
    renamed = rename_file(store, _FRESH, "/data/docs/fresh.txt")
    assert renamed.status == STATUS_OK
    assert "fresh.txt" not in _names(tree, _DATA)
    assert "fresh.txt" in _names(tree, "/data/docs")
    (docs / "a.txt").unlink()
    (host / "extra.txt").write_text("e\n", encoding="utf-8")
    tree.refresh_all()
    assert "a.txt" not in _names(tree, "/data/docs")
    assert "extra.txt" in _names(tree, _DATA)


def test_create_document_adds_the_file_to_a_loaded_folder(store) -> None:
    tree = FileTree(store)
    tree.list_children(_DATA)
    result = execute_tool(store, TOOL_CREATE_DOCUMENT, _DOC)
    assert result.status == STATUS_OK
    assert "draft.docx" in _names(tree, _DATA)


def test_ds_store_and_bak_hide_until_asked_and_denied_names_stay_hidden(store) -> None:
    host = store.resolve(_DATA)[1]
    (host / ".DS_Store").write_bytes(b"x")
    (host / "note.md.bak").write_text("old\n", encoding="utf-8")
    (host / ".ssh").mkdir()
    tree = FileTree(store)
    hidden = {entry.name for entry in tree.list_children(_DATA)}
    assert ".DS_Store" not in hidden
    assert "note.md.bak" not in hidden
    assert ".ssh" not in hidden
    tree.set_show_hidden(True)
    shown = {entry.name for entry in tree.list_children(_DATA)}
    assert ".DS_Store" in shown
    assert "note.md.bak" in shown
    assert ".ssh" not in shown
