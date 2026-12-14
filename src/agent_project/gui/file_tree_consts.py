"""Labels, ids and numbers of the file tree actions: context menu, dialogs, drag."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt

ITEM_NEW_FILE = "new_file"
ITEM_NEW_FOLDER = "new_folder"
ITEM_RENAME = "rename"
ITEM_TRASH = "trash"
ITEM_DELETE = "delete"
ITEM_EMPTY_TRASH = "empty_trash"
ITEM_COPY_VIRTUAL = "copy_virtual"
ITEM_COPY_REAL = "copy_real"
ITEM_REVEAL = "reveal"
ITEM_OPEN = "open"

LABEL_NEW_FILE = "New file"
LABEL_NEW_FOLDER = "New folder"
LABEL_RENAME = "Rename"
LABEL_MOVE_TO_TRASH = "Move to Trash"
LABEL_DELETE = "Delete…"
LABEL_DELETE_PERMANENT = "Delete permanently…"
LABEL_EMPTY_TRASH = "Empty Trash…"
LABEL_REVEAL_FINDER = "Reveal in Finder"
LABEL_OPEN = "Open"

REASON_TRASH_EMPTY = "Trash is empty"
REASON_TRASH_SEALED = "Nothing new can be created in Trash."
REASON_ROOT_FIXED = "A root cannot be renamed or deleted."
REASON_REMOTE_REVEAL = "Only local files can be shown in Finder."
REASON_NO_REAL_PATH = "This path has no real location."
FAILED_MESSAGE = "That could not be done."

DEFAULT_FILE_NAME = "untitled.txt"
DEFAULT_FOLDER_NAME = "untitled folder"
MENU_NAME = "file-tree-menu"
EDIT_NAME = "file-tree-edit"
EDIT_ERROR_NAME = "file-tree-edit-error"
EDIT_ERROR_GAP = 2

CHOICE_FILE = "file"
CHOICE_PATH = "path"
CHOICE_CANCEL = "cancel"
CHOICE_TRASH = "trash"
CHOICE_DELETE = "delete"
CHOICE_EMPTY = "empty"
LABEL_CANCEL = "Cancel"
LABEL_REPLACE = "Replace"
LABEL_KEEP_BOTH = "Keep both"
LABEL_DELETE_CONFIRM = "Delete"
LABEL_EMPTY_CONFIRM = "Empty Trash"
LABEL_UNDO = "Undo"
TRUST_PATH_GAP = "  "

TITLE_EXISTS = "Name already in use"
TITLE_TRUST = "Trust to change files"
TITLE_DELETE = "Delete permanently"
TITLE_EMPTY_TRASH = "Empty Trash"
TITLE_UNSAVED = "Unsaved changes"
TITLE_TRANSFER = "Moving"
TEXT_EXISTS = "“{name}” already exists in that folder."
TEXT_TRUST = "Changing “{name}” needs your trust. This does not give the agent access."
TEXT_DELETE = "Permanently delete “{name}”? This can't be undone."
TEXT_DELETE_FOLDER = (
    "Permanently delete the folder “{name}” and its contents "
    "({count} {items})? This can't be undone."
)
TEXT_DELETE_FOLDER_UNCOUNTED = (
    "Permanently delete the folder “{name}” and its contents? This can't be undone."
)
TEXT_EMPTY_TRASH = "Permanently delete {count} {items} in Trash?"
TEXT_UNSAVED = (
    "The folder “{name}” holds files with unsaved changes. Move it to Trash anyway?"
)
TEXT_MOVED_TO_TRASH = "Moved “{name}” to Trash"
NOUN_ITEM = "item"
NOUN_ITEMS = "items"
TEXT_COPYING = "Copying “{name}”…"
TEXT_KEPT_ORIGINAL = "Transfer cancelled. The original was kept."
TEXT_CANCELLING = "Finishing the copy, the original stays…"
DIALOG_WIDTH = 380

# Drag and drop
EXPAND_HOVER_MS = 700
GUI_TREE_MIME = "application/x-agentic-tree-item"
TRANSFER_LARGE_BYTES = 8 * 1024 * 1024
TRANSFER_SCAN_LIMIT = 2000
# Qt maps Ctrl+click to a right click on macOS, so only other systems need it here.
CTRL_CLICK_MODIFIER = (
    Qt.KeyboardModifier.NoModifier
    if sys.platform == "darwin"
    else Qt.KeyboardModifier.ControlModifier
)
