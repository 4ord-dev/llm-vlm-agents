"""Labels and ids of the file viewer chrome."""

from __future__ import annotations

from agent_project.files.viewer import (
    FILE_MARKDOWN,
    FILE_SVG,
    FILE_TEXT,
    MODE_EDITING,
    MODE_READING,
    MODE_SPLIT,
    MODE_VISUAL,
)

EDITOR_KINDS = (FILE_TEXT, FILE_MARKDOWN, FILE_SVG)
VIEWER_BACK = "Back"
VIEWER_MODE_READING = "Reading"
VIEWER_MODE_EDITING = "Editing"
VIEWER_MODE_LABELS = {
    MODE_READING: VIEWER_MODE_READING,
    MODE_EDITING: VIEWER_MODE_EDITING,
    MODE_VISUAL: "Visual",
    MODE_SPLIT: "Split",
}
VIEWER_LOCK_NAME = "viewer-lock"

ITEM_COPY_VIRTUAL = "copy_virtual"
ITEM_COPY_REAL = "copy_real"
ITEM_SAVE = "save"
ITEM_REVEAL = "reveal"
LABEL_COPY_VIRTUAL = "Copy virtual path"
LABEL_COPY_REAL = "Copy real path"
LABEL_SAVE = "Save changes"
LABEL_REVEAL = "Reveal in tree"

LABEL_TRUST_FILE = "Trust this file"
LABEL_TRUST_PATH = "Trust the whole virtual path"
LABEL_TRUST_CANCEL = "Cancel"
TRUST_PATH_GAP = "  "
VIRTUAL_ROOT = "/"

BODY_NAME = "viewer-body"
PLACEHOLDER_ICON = "file"
PLACEHOLDER_ICON_PX = 48
SIZE_STEP = 1024
SIZE_UNITS = ("B", "KB", "MB", "GB")
SIZE_DECIMALS = {"B": 0, "KB": 1, "MB": 1, "GB": 1}

MODIFIED_DOT = "\u25cf"
TAB_SPACES = 4
NEXT_TICK_MS = 0
SAVE_FAILED = "That file could not be saved."
SAVE_NO_BASELINE = "That file cannot be saved right now."
FILE_DELETED = "File was deleted"
MODE_HINT_TEXT = "Click here to switch to editing"
MODE_HINT_NAME = "mode-hint"
MODE_HINT_MS = 3000
MODE_PULSE_MS = 300
MODE_PULSE_COUNT = 2
MODE_PULSE_KEY = "mode-pulse"

LABEL_LINE_NUMBERS = "Line numbers"
LINE_NUMBERS_BUTTON_NAME = "line-numbers-toggle"

LIVE_EXIT_MS = 250
LIVE_FADE_MS = 600
LIVE_SLIDE_MS = 200
LIVE_DIFF_KEY = "live-diff"
CONFLICT_TITLE = "The agent changed this file while you were editing."
LABEL_KEEP_MINE = "Keep my edits"
LABEL_LOAD_AGENT = "Load agent's version"
LABEL_SHOW_DIFF = "Show diff"
CONFLICT_BAR_NAME = "conflict-bar"
DIFF_REMOVED_MARK = "- "
DIFF_ADDED_MARK = "+ "
DIFF_VIEW_MAX_LINES = 8
