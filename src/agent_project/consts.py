"""Limits and names for one agent run."""

MAX_MODEL_STEPS = 15
MAX_RUN_COST_USD = 0.02
MAX_READ_CHARS = 8000
MAX_SEARCH_HITS = 20
MAX_SEARCH_FILE_CHARS = 4000
MAX_LIST_ENTRIES = 100
MAX_IMAGE_FACTS = 8
MAX_FACT_LABEL_CHARS = 64
MAX_FACT_VALUE_CHARS = 160
MAX_QUERY_CHARS = 128
MAX_VIRTUAL_PATH_CHARS = 512
MAX_REPEAT_TOOL_CALLS = 15
MAX_ATTACHED_IMAGES = 4
MAX_NOTE_NAME_CHARS = 64
MAX_NOTE_BODY_CHARS = 2000
MAX_NOTE_LABEL_CHARS = 64
MAX_CHECKLIST_ITEMS = 40
NOTES_DIR_NAME = "notes"
NOTE_KIND_QUICK = "quick"
NOTE_KIND_LABELED = "labeled"
NOTE_KIND_DATETIME = "datetime"
NOTE_KIND_CHECKLIST = "checklist"
NOTE_KIND_OTHER = "other"
NOTE_KINDS = (
    NOTE_KIND_QUICK,
    NOTE_KIND_LABELED,
    NOTE_KIND_DATETIME,
    NOTE_KIND_CHECKLIST,
    NOTE_KIND_OTHER,
)
NOTE_STAMP_FORMAT = "%Y%m%d-%H%M%S"
NS_PER_SECOND = 1_000_000_000
MS_PER_SECOND = 1000
MIN_CALENDAR_YEAR = 1970
MAX_CALENDAR_YEAR = 2100
CALENDAR_FIRST_WEEKDAY = 0
TUI_TABLE_MAX_CELL_CHARS = 28

DEFAULT_MOUNT_VIRTUAL = "/data"
DEFAULT_MOUNT_HOST_NAME = "data"
NOTES_MOUNT_VIRTUAL = "/notes"
DEFAULT_TRACE_NAME = "agent.jsonl"
SESSION_FILE_NAME = "session.json"
SESSIONS_DIR_NAME = "sessions"
SESSION_ID_CHARS = 12
SESSION_TITLE_MAX_CHARS = 48
NEW_CHAT_TITLE = "New chat"
TRACES_DIR_NAME = "traces"
TUI_INPUT_HEIGHT = 3
TUI_FOLD_RESULT_LINES = 8
TUI_SIDEBAR_WIDTH = 24

IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp", ".gif")
TEXT_SUFFIXES = (
    ".txt",
    ".md",
    ".json",
    ".csv",
    ".log",
    ".py",
    ".toml",
    ".yml",
    ".yaml",
)

TOOL_LIST_STORE = "list_store"
TOOL_SEARCH_STORE = "search_store"
TOOL_READ_FILE = "read_file"
TOOL_INSPECT_IMAGE = "inspect_image"
TOOL_IMAGE_FACTS = "image_facts"
TOOL_ADD_NOTE = "add_note"
TOOL_DELETE_FILE = "delete_file"
TOOL_READ_CLOCK = "read_clock"
TOOL_READ_CALENDAR = "read_calendar"
TOOL_LIST_NOTES = "list_notes"
TOOL_READ_NOTE = "read_note"
TOOL_CREATE_NOTE = "create_note"
TOOL_UPDATE_NOTE = "update_note"
TOOL_REMOVE_NOTE = "remove_note"
ACTION_DELETE = "delete"

STATUS_OK = "ok"
STATUS_NOT_FOUND = "not_found"
STATUS_ALREADY_EXISTS = "already_exists"
STATUS_CONFIRMATION_REQUIRED = "confirmation_required"
STATUS_DENIED = "denied"
STATUS_INVALID = "invalid"

STOP_COMPLETED = "completed"
STOP_MAX_STEPS = "max_steps"
STOP_MAX_COST = "max_cost"
STOP_REPEATED_TOOLS = "repeated_tools"
STOP_EMPTY_REPLY = "empty_reply"
EXIT_INTERRUPTED = 130

STOP_MESSAGES = {
    STOP_MAX_STEPS: f"Stopped: reached the {MAX_MODEL_STEPS}-step model limit.",
    STOP_MAX_COST: f"Stopped: reached the USD {MAX_RUN_COST_USD:.2f} run limit.",
    STOP_REPEATED_TOOLS: "Stopped: the same tool call repeated without progress.",
    STOP_EMPTY_REPLY: "Stopped: the model returned an empty reply.",
}
