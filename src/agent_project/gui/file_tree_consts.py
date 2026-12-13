"""Labels, ids and numbers of the file tree actions: context menu, dialogs, drag."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt

ITEM_NEW_FILE = "new_file"
ITEM_NEW_FOLDER = "new_folder"
ITEM_RENAME = "rename"
ITEM_DELETE = "delete"
ITEM_COPY_VIRTUAL = "copy_virtual"
ITEM_COPY_REAL = "copy_real"
ITEM_REVEAL = "reveal"
ITEM_OPEN = "open"

LABEL_NEW_FILE = "New file"
LABEL_NEW_FOLDER = "New folder"
LABEL_RENAME = "Rename"
LABEL_DELETE = "Delete"
LABEL_REVEAL_FINDER = "Reveal in Finder"
LABEL_OPEN = "Open"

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
LABEL_CANCEL = "Cancel"
LABEL_REPLACE = "Replace"
LABEL_KEEP_BOTH = "Keep both"
LABEL_MOVE_TO_TRASH = "Move to Trash"
TRUST_PATH_GAP = "  "

TITLE_EXISTS = "Name already in use"
TITLE_TRUST = "Trust to change files"
TITLE_DELETE = "Move to Trash"
TITLE_TRANSFER = "Moving"
TEXT_EXISTS = "“{name}” already exists in that folder."
TEXT_TRUST = "Changing “{name}” needs your trust. This does not give the agent access."
TEXT_DELETE = "Move “{name}” to Trash?"
TEXT_DELETE_FOLDER = "Move the folder “{name}” and its contents to Trash?"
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
