"""Limits and names for one agent run."""

MAX_MODEL_STEPS = 12
MAX_RUN_COST_USD = 0.10
MAX_RUN_TOKENS = 200_000
MAX_RUN_SECONDS = 600
MAX_READ_CHARS = 8000
MAX_SEARCH_HITS = 20
MAX_SEARCH_FILE_CHARS = 4000
MAX_LIST_ENTRIES = 100
MAX_IMAGE_FACTS = 8
MAX_FACT_LABEL_CHARS = 64
MAX_FACT_VALUE_CHARS = 160
MAX_QUERY_CHARS = 128
MAX_QUESTION_CHARS = 500
MAX_SEARCH_SCANNED_FILES = 2000
SEARCH_MIN_TOKEN_CHARS = 3
SEARCH_PHRASE_SCORE = 10
SEARCH_NAME_SCORE = 4
SEARCH_PATH_SCORE = 2
SEARCH_TEXT_SCORE = 1
TOOL_ASK_CORPUS = "ask_corpus"
VOICE_MAX_SPEAK_CHARS = 1200
VOICE_MAX_SECONDS = 30.0
VOICE_SILENCE_SECONDS = 1.2
VOICE_NO_SPEECH_SECONDS = 8.0
VOICE_BLOCK_SECONDS = 0.03
VOICE_PREWARM_DELAY_MS = 800
VOICE_SPEECH_RMS = 0.015
VOICE_LEVEL_FULL_RMS = 0.12
VOICE_ATTACK_MS = 40
VOICE_RELEASE_MS = 220
VOICE_RING_COUNT = 3
VOICE_RING_REACH_PX = 12
GUI_DEBUG_VOICE_ENV = "AGENTIC_DEBUG_VOICE"
VOICE_STATUS_TEXT = {
    "starting": "Starting the microphone\u2026",
    "listening": "Listening \u2014 click the microphone to stop",
    "stopping": "Stopping\u2026",
    "transcribing": "Transcribing\u2026",
}
VOICE_TIPS = {
    "idle": "Dictate",
    "starting": "Starting\u2026 click to cancel",
    "listening": "Listening \u2014 click to stop",
    "stopping": "Stopping\u2026",
    "transcribing": "Transcribing\u2026",
    "error": "Dictate",
}
VOICE_SAMPLE_RATE = 16000
VOICE_WHISPER_MODEL = "base"
VOICE_WHISPER_DEVICE = "cpu"
VOICE_WHISPER_COMPUTE = "int8"
VOICE_WHISPER_MPS_DEVICE = "mps"
VOICE_WHISPER_MPS_COMPUTE = "float16"
VOICE_WHISPER_DEVICE_ENV = "AGENTIC_WHISPER_DEVICE"
WINDOW_STRIP_MIN_WIDTH_PX = 120
WINDOW_STRIP_MIN_HEIGHT_PX = 40
VOICE_SAY_PROGRAM = "say"
VOICE_TTS_MISSING = (
    "No speech engine found. On macOS `say` is used; elsewhere install the "
    "voice extra (pip install pyttsx3)."
)
VOICE_STT_MISSING = (
    "Speech input is not installed. Install the extra: uv sync --extra voice"
)
VOICE_ON_MESSAGE = "Speaking answers: on"
VOICE_OFF_MESSAGE = "Speaking answers: off"
TOOL_EXTRACT_FRAMES = "extract_frames"
VIDEO_SUFFIXES = (".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v")
MAX_VIDEO_FRAMES = 8
DEFAULT_VIDEO_FRAMES = 4
VIDEO_TOOL_TIMEOUT_S = 60
VIDEO_FRAME_NAME = "frame-%02d.jpg"
VIDEO_FRAMES_SUFFIX = "-frames"
ENV_FFMPEG = "AGENTIC_FFMPEG"
POSTER_SUFFIX = ".poster.jpg"
POSTER_SEEK = "0"
POSTER_FRAMES = "1"
POSTER_QUALITY = "2"
FRAMES_UNAVAILABLE = "video frames unavailable"
FRAMES_OWNER = "Video frames are unavailable: {detail}."
FRAMES_DETAIL_MISSING = "the ffmpeg program was not found"
FRAMES_DETAIL_EMPTY = "no frames were read"
DEFAULT_FRAME_RATE = "1"
FRAME_EVERY_SECONDS = 1
SECONDS_PER_MINUTE = 60
GRID_FILE_NAME = "grid.png"
GRID_MAX_WIDTH_PX = 1280
TILE_MAX_PX = 320
LABEL_BAR_PX = 22
LABEL_FONT_PX = 14
LABEL_TEXT_PAD = 4
GRID_GAP_PX = 8
SHEET_BG = (16, 16, 18)
TILE_BG = (48, 48, 52)
LABEL_BG = (24, 24, 28)
LABEL_INK = (245, 245, 245)
VIDEO_RULE = (
    "For video, first inspect the frame grid; open a single frame only "
    "to inspect a detail."
)
FACTS_SKIP_FRAMES = "image_facts is not used for video frames or the frame grid."
CORPUS_VIRTUAL_ROOT = "/corpus"
OPEN_TRAILING_PUNCTUATION = ".,;:!?)]}'\"`"
OPEN_LEADING_PUNCTUATION = "([{'\"`"
OPEN_NOT_FOUND_MESSAGE = "{virtual} is not in the store."
GUI_TOAST_MS = 3500
GUI_TOAST_UNDO_MS = 6000
GUI_TOAST_ACTION_GAP_PX = 12
GUI_TOAST_MARGIN_PX = 24
GUI_OPEN_LABEL = "Open"
GUI_REVEAL_LABEL = "Reveal in Finder"
CORPUS_UNAVAILABLE_MESSAGE = "The corpus search is not available."
MAX_VIRTUAL_PATH_CHARS = 512
MAX_REPEAT_TOOL_CALLS = MAX_MODEL_STEPS
MAX_ATTACHED_IMAGES = 4
MAX_NOTE_NAME_CHARS = 64
MAX_NOTE_BODY_CHARS = 2000
MAX_NOTE_LABEL_CHARS = 64
MAX_FILE_BODY_CHARS = 2000
MAX_MCP_NAME_CHARS = 32
MAX_MCP_TOOL_CHARS = 64
MAX_MCP_ARGS_CHARS = 4000
MAX_MCP_TOOLS_LISTED = 40
MAX_MCP_COMMAND_CHARS = 512
MAX_MCP_URL_CHARS = 512
MAX_MCP_CWD_CHARS = 512
MAX_MCP_ARG_COUNT = 16
MAX_MCP_ARG_CHARS = 256
MAX_INTERACTIVE_TITLE_CHARS = 80
MAX_INTERACTIVE_CODE_CHARS = 8000
MAX_INTERACTIVE_PER_TURN = 3
INTERACTIVE_ID_CHARS = 32
MAX_CALC_EXPR_CHARS = 80
MAX_CALC_POW = 8
TOOL_SHOW_WIDGET = "show_widget"
TOOL_WIDGET_HELP = "widget_help"
WIDGET_MAX_TITLE_CHARS = 80
WIDGET_MAX_STATE_KEYS = 32
WIDGET_MAX_STRING_CHARS = 200
WIDGET_MAX_TEXT_CHARS = 500
WIDGET_MAX_LIST_ITEMS = 50
WIDGET_MAX_CHILDREN = 20
WIDGET_MAX_NODES = 80
WIDGET_MAX_GRID_SIDE = 20
WIDGET_MAX_OPTIONS = 20
WIDGET_MAX_SLIDER_STEPS = 1000
WIDGET_MAX_BUTTON_ACTIONS = 10
WIDGET_MAX_ACTIONS_PER_EVENT = 50
WIDGET_MAX_IF_DEPTH = 4
WIDGET_MAX_EXPR_CHARS = 200
WIDGET_MAX_INT_BITS = 256
WIDGET_MAX_INTERMEDIATE = 2000
WIDGET_MAX_CALL_ARGS = 3
WIDGET_MAX_GAP = 32
WIDGET_DEFAULT_GAP = 8
WIDGET_DRY_RUN_SEED = 0
WIDGET_MAX_STATE_CELLS = 400
WIDGET_MAX_CELL_TEMPLATE = 120
WIDGET_MIN_TICK_MS = 100
WIDGET_MAX_TICK_MS = 5000
WIDGET_CELL_STYLES = ("empty", "snake", "food", "wall", "hit", "accent", "muted")
WIDGET_KEY_NAMES = (
    "ArrowUp",
    "ArrowDown",
    "ArrowLeft",
    "ArrowRight",
    "Space",
    "Enter",
    "Escape",
    *"abcdefghijklmnopqrstuvwxyz0123456789",
)
WIDGET_CLICK_TO_PLAY = (
    "Click to play \u00b7 \u2190 \u2191 \u2192 \u2193 \u00b7 Esc to release"
)
WIDGET_TUI_CELL_COLORS = {
    "empty": "#1f2430",
    "snake": "#6aa0ff",
    "food": "#5ad68c",
    "wall": "#7a8290",
    "hit": "#ff6b6b",
    "accent": "#467df0",
    "muted": "#3a4150",
}
WIDGET_TUI_KEY_NAMES = {
    "up": "ArrowUp",
    "down": "ArrowDown",
    "left": "ArrowLeft",
    "right": "ArrowRight",
    "space": "Space",
    "enter": "Enter",
    "escape": "Escape",
}
WIDGET_MAX_REPORTED_ERRORS = 8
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

APP_NAME = "Agentic"
APP_DIR_NAME = ".agentic"
AGENTIC_HOME_ENV = "AGENTIC_HOME"
USAGE_FILE_NAME = "usage.jsonl"
USAGE_DAY_BUCKETS = 24
USAGE_WEEK_BUCKETS = 7
USAGE_MONTH_BUCKETS = 30
USAGE_TABLE_LIMIT = 500
USAGE_AXIS_FLOOR = 10
USAGE_AXIS_MANTISSAS = (1, 2, 5, 10)
WORKSPACE_FILE_SUFFIX = ".agentic-workspace"
ATTACHMENTS_DIR_NAME = "attachments"
WORKSPACE_NAME_MAX_CHARS = 64
WORKSPACE_VIRTUAL_POSTFIX = "-ws"
DEFAULT_MOUNT_VIRTUAL = "/data"
DEFAULT_MOUNT_HOST_NAME = "data"
NOTES_MOUNT_VIRTUAL = "/notes"
TRASH_MOUNT_VIRTUAL = "/trash"
TRASH_DIR_NAME = "trash"
TRASH_LABEL = "Trash"
TRASH_INFO_NAME = ".info"
LEGACY_TRASH_NAME = ".trash"
TRASH_COLLISION_START = 2
TRASH_TIME_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
DELETE_PERMANENT = "deleted"
RESERVED_VIRTUAL_ROOTS = (
    DEFAULT_MOUNT_VIRTUAL,
    NOTES_MOUNT_VIRTUAL,
    TRASH_MOUNT_VIRTUAL,
)
DEVICE_NAMESPACE_ROOTS = ("/home", "/device", "/port", "/bluetooth")
DEFAULT_TRACE_NAME = "agent.jsonl"
SESSION_FILE_NAME = "session.json"
SESSIONS_DIR_NAME = "sessions"
SESSION_ID_CHARS = 12
SESSION_TITLE_MAX_CHARS = 48
SESSION_DRAFT_KEY = "draft"
DRAFT_TEXT_KEY = "text"
DRAFT_ATTACHMENTS_KEY = "attachments"
NEW_CHAT_TITLE = "New chat"
ATTACHMENTS_CHAT_TITLE = "Attachments"
TRACES_DIR_NAME = "traces"
TUI_INPUT_HEIGHT = 3
TUI_MENUBAR_HEIGHT = 2
TUI_ATTACH_WIDTH = 16
TUI_MENU_ITEM_MIN_WIDTH = 9
GOAL_PREFIX = "Goal: "
MOUNTS_PREFIX = "\nMounted stores: "
ATTACH_ONLY_HINT = "The owner sent only files, no text. Look at them."
GUI_INTERNAL_ERROR = "Something went wrong while showing the reply; it was saved."
GUI_ANSWER_ROW = "answer"
GUI_EMPTY_REPLY = "The model returned an empty reply. Try again or switch the model."
GUI_BUSY_HINT = "Still working on the previous message. Press Esc to stop it."
GUI_CHAT_YOU_TITLE = "You"
GUI_CHAT_AGENT_TITLE = "Agent"
GUI_ATTACH_TILE_PX = 72
GUI_ATTACH_TILE_RADIUS = 14
GUI_ATTACH_REMOVE_DIAMETER_PX = 18
GUI_ATTACH_REMOVE_HIT_PX = 24
GUI_ATTACH_REMOVE_MARGIN_PX = 4
GUI_ATTACH_REMOVE_GLYPH_PX = 3
GUI_ATTACH_REMOVE_TIP = "Remove"
GUI_ATTACH_HOVER_SHADE = (0, 0, 0, 110)
GUI_ATTACH_REMOVE_FILL = (14, 17, 26, 220)
GUI_PLAY_BADGE_PX = 22
GUI_PLAY_MARK = "▶"
GUI_ATTACH_CANT_OPEN = "Can't open this file"
GUI_FOLLOW_SLACK_PX = 24
GUI_WHEEL_SCROLL_MS = 180
WHEEL_NOTCH_UNITS = 120
BACKDROP_SCROLL_THROTTLE_MS = 32
BACKDROP_SCROLL_SETTLE_MS = 80
BACKDROP_CONTENT_DEBOUNCE_MS = 60
GUI_BUBBLE_MAX_WIDTH = 520
GUI_BUBBLE_MIN_WIDTH = 360
GUI_WRAP_TOKEN_CHARS = 40
GUI_CONFIRM_TITLE = "Agent needs permission"
GUI_CONFIRM_BLOCK = "Block"
GUI_CONFIRM_ALLOW = "Allow that time"
GUI_SETTINGS_TITLE = "Settings"
GUI_SETTINGS_MENU = "Settings"
GUI_SETTINGS_ACTION = "Settings…"
GUI_MCP_START = "Start MCP server"
GUI_MCP_STOP = "Stop MCP server"
GUI_LOCKED_PLACEHOLDER = "Set in .env"
GUI_SETTINGS_WIDTH = 640
GUI_SETTINGS_HEIGHT = 560
GUI_INPUT_MIN_WIDTH = 280
GUI_COMBO_POPUP_MIN_WIDTH = 200
GUI_CONFIRM_WIDTH = 460
GUI_QUIT_TITLE = "Unsaved changes"
GUI_QUIT_MESSAGE = "These files have unsaved changes:"
GUI_QUIT_SAVE_ALL = "Save all"
GUI_QUIT_DISCARD = "Discard"
GUI_QUIT_CANCEL = "Cancel"
GUI_QUIT_NOT_SAVED = "{name} was not saved: {reason}"
TUI_FOLD_RESULT_LINES = 8
TUI_SIDEBAR_WIDTH = 24
SECONDS_PER_MINUTE = 60
MINUTES_PER_HOUR = 60
HOURS_PER_DAY = 24
DAYS_PER_WEEK = 7
SIDEBAR_AGE_TICK_SECONDS = SECONDS_PER_MINUTE
TUI_SIDEBAR_CHROME = 4
CHAT_TITLE_CHARS = TUI_SIDEBAR_WIDTH - TUI_SIDEBAR_CHROME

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
TOOL_CREATE_FILE = "create_file"
TOOL_WRITE_TEXT_FILE = "write_text_file"
WRITE_TEXT_SUFFIXES = (".md", ".txt")
WRITE_MODE_APPEND = "append"
WRITE_MODE_REPLACE = "replace"
BAK_SUFFIX = ".bak"
TOOL_RENAME_FILE = "rename_file"
TOOL_DELETE_FILE = "delete_file"
TOOL_TRASH_FILE = "trash_file"
TOOL_LIST_TRASH = "list_trash"
TOOL_EMPTY_TRASH = "empty_trash"
TOOL_RUN_SHELL = "run_shell"
TOOL_DESK_MCP_STATUS = "desk_mcp_status"
TOOL_SET_DESK_MCP = "set_desk_mcp"
TOOL_LIST_MCP_SERVERS = "list_mcp_servers"
TOOL_LIST_MCP_TOOLS = "list_mcp_tools"
TOOL_CALL_MCP_TOOL = "call_mcp_tool"
TOOL_ADD_MCP_SERVER = "add_mcp_server"
TOOL_UPDATE_MCP_SERVER = "update_mcp_server"
TOOL_REMOVE_MCP_SERVER = "remove_mcp_server"
TOOL_CHECK_MCP_SERVER = "check_mcp_server"
TOOL_SHOW_INTERACTIVE = "show_interactive"
INTERACTIVE_DISABLED_MESSAGE = "Interactive widgets are turned off in Settings."
TOOL_READ_CLOCK = "read_clock"
TOOL_READ_CALENDAR = "read_calendar"
TOOL_LIST_NOTES = "list_notes"
TOOL_READ_NOTE = "read_note"
TOOL_CREATE_NOTE = "create_note"
TOOL_UPDATE_NOTE = "update_note"
TOOL_REMOVE_NOTE = "remove_note"
ACTION_DELETE = "delete"
ACTION_TRASH = "trash"
ACTION_EMPTY_TRASH = "empty_trash"
ONE_ITEM = 1
TRASH_ONE_SUBJECT = "1 item"
TRASH_MANY_SUBJECT = "{count} items"
RESULT_TRASHED = "trashed"
ACTION_SHELL = "shell"
ACTION_UPDATE = "update"
ACTION_MCP_ADMIN = "mcp_admin"
ACTION_DESK_MCP = "desk_mcp"
ACTION_MCP_CALL = "mcp_call"
ACTION_PRINT = "print"
ACTION_PRINT_CANCEL = "print_cancel"
ACTION_OVERWRITE = "overwrite"
TOOL_CREATE_DOCUMENT = "create_document"
TOOL_READ_DOCUMENT = "read_document"
TOOL_EDIT_DOCUMENT = "edit_document"
TOOL_CREATE_SPREADSHEET = "create_spreadsheet"
TOOL_READ_SHEET = "read_sheet"
TOOL_WRITE_CELLS = "write_cells"
TOOL_ADD_SHEET = "add_sheet"
TOOL_EXPORT_PDF = "export_pdf"
TOOL_LIST_PRINTERS = "list_printers"
TOOL_PREPARE_PRINT = "prepare_print"
TOOL_PRINT_DOCUMENT = "print_document"
TOOL_CANCEL_PRINT_JOB = "cancel_print_job"
# Sensitive tool -> the grant the owner gives for one call.
TOOL_ACTIONS = {
    TOOL_DELETE_FILE: ACTION_DELETE,
    TOOL_TRASH_FILE: ACTION_TRASH,
    TOOL_EMPTY_TRASH: ACTION_EMPTY_TRASH,
    TOOL_REMOVE_NOTE: ACTION_DELETE,
    TOOL_RUN_SHELL: ACTION_SHELL,
    TOOL_UPDATE_NOTE: ACTION_UPDATE,
    TOOL_ADD_MCP_SERVER: ACTION_MCP_ADMIN,
    TOOL_UPDATE_MCP_SERVER: ACTION_MCP_ADMIN,
    TOOL_REMOVE_MCP_SERVER: ACTION_MCP_ADMIN,
    TOOL_SET_DESK_MCP: ACTION_DESK_MCP,
    TOOL_CALL_MCP_TOOL: ACTION_MCP_CALL,
    TOOL_PRINT_DOCUMENT: ACTION_PRINT,
    TOOL_CANCEL_PRINT_JOB: ACTION_PRINT_CANCEL,
    TOOL_EDIT_DOCUMENT: ACTION_OVERWRITE,
    TOOL_WRITE_CELLS: ACTION_OVERWRITE,
    TOOL_ADD_SHEET: ACTION_OVERWRITE,
    TOOL_WRITE_TEXT_FILE: ACTION_OVERWRITE,
}
CONFIRM_BLOCK_MESSAGE = "Python blocked {tool} until the owner confirms."
DENIED_BY_OWNER = (
    "The owner said NO to {tool} on {subject}. Nothing was done. "
    "Do not retry or ask again; tell the owner it was not done and "
    "offer a different option or stop."
)
DESK_MCP_SUBJECT = "desk MCP server {state}"
MCP_CALL_SUBJECT = "{server}/{tool}"

# How much a tool can hurt: read = changes nothing, reversible = creates or
# moves without losing data, sensitive = overwrites, deletes or reaches outward
# (needs one owner grant per call).
SENSITIVITY_READ = "read"
SENSITIVITY_REVERSIBLE = "reversible"
SENSITIVITY_SENSITIVE = "sensitive"
TOOL_SENSITIVITY = {
    TOOL_LIST_STORE: SENSITIVITY_READ,
    TOOL_SEARCH_STORE: SENSITIVITY_READ,
    TOOL_READ_FILE: SENSITIVITY_READ,
    TOOL_INSPECT_IMAGE: SENSITIVITY_READ,
    TOOL_IMAGE_FACTS: SENSITIVITY_REVERSIBLE,
    TOOL_EXTRACT_FRAMES: SENSITIVITY_REVERSIBLE,
    TOOL_ASK_CORPUS: SENSITIVITY_READ,
    TOOL_CREATE_FILE: SENSITIVITY_REVERSIBLE,
    TOOL_WRITE_TEXT_FILE: SENSITIVITY_SENSITIVE,
    TOOL_RENAME_FILE: SENSITIVITY_REVERSIBLE,
    TOOL_DELETE_FILE: SENSITIVITY_SENSITIVE,
    TOOL_TRASH_FILE: SENSITIVITY_SENSITIVE,
    TOOL_LIST_TRASH: SENSITIVITY_READ,
    TOOL_EMPTY_TRASH: SENSITIVITY_SENSITIVE,
    TOOL_RUN_SHELL: SENSITIVITY_SENSITIVE,
    TOOL_READ_CLOCK: SENSITIVITY_READ,
    TOOL_READ_CALENDAR: SENSITIVITY_READ,
    TOOL_LIST_NOTES: SENSITIVITY_READ,
    TOOL_READ_NOTE: SENSITIVITY_READ,
    TOOL_CREATE_NOTE: SENSITIVITY_REVERSIBLE,
    TOOL_UPDATE_NOTE: SENSITIVITY_SENSITIVE,
    TOOL_REMOVE_NOTE: SENSITIVITY_SENSITIVE,
    TOOL_DESK_MCP_STATUS: SENSITIVITY_READ,
    TOOL_SET_DESK_MCP: SENSITIVITY_SENSITIVE,
    TOOL_LIST_MCP_SERVERS: SENSITIVITY_READ,
    TOOL_LIST_MCP_TOOLS: SENSITIVITY_READ,
    TOOL_CALL_MCP_TOOL: SENSITIVITY_SENSITIVE,
    TOOL_ADD_MCP_SERVER: SENSITIVITY_SENSITIVE,
    TOOL_UPDATE_MCP_SERVER: SENSITIVITY_SENSITIVE,
    TOOL_REMOVE_MCP_SERVER: SENSITIVITY_SENSITIVE,
    TOOL_CHECK_MCP_SERVER: SENSITIVITY_READ,
    TOOL_SHOW_WIDGET: SENSITIVITY_READ,
    TOOL_WIDGET_HELP: SENSITIVITY_READ,
    TOOL_SHOW_INTERACTIVE: SENSITIVITY_READ,
    TOOL_LIST_PRINTERS: SENSITIVITY_READ,
    TOOL_PREPARE_PRINT: SENSITIVITY_REVERSIBLE,
    TOOL_PRINT_DOCUMENT: SENSITIVITY_SENSITIVE,
    TOOL_CANCEL_PRINT_JOB: SENSITIVITY_SENSITIVE,
    TOOL_CREATE_DOCUMENT: SENSITIVITY_REVERSIBLE,
    TOOL_READ_DOCUMENT: SENSITIVITY_READ,
    TOOL_EDIT_DOCUMENT: SENSITIVITY_SENSITIVE,
    TOOL_CREATE_SPREADSHEET: SENSITIVITY_REVERSIBLE,
    TOOL_READ_SHEET: SENSITIVITY_READ,
    TOOL_WRITE_CELLS: SENSITIVITY_SENSITIVE,
    TOOL_ADD_SHEET: SENSITIVITY_SENSITIVE,
    TOOL_EXPORT_PDF: SENSITIVITY_REVERSIBLE,
}
SENSITIVE_TOOLS = frozenset(TOOL_ACTIONS)

STATUS_OK = "ok"
STATUS_NOT_FOUND = "not_found"
STATUS_ALREADY_EXISTS = "already_exists"
STATUS_CONFIRMATION_REQUIRED = "confirmation_required"
STATUS_DENIED = "denied"
STATUS_INVALID = "invalid"
STATUS_NOT_EXECUTED = "not_executed"
NOT_EXECUTED_MESSAGE = (
    "Not executed: one action per step. Call it again after the first result."
)
PARALLEL_ACTION_LINE = "Call independent tools together in one turn when you can."
SINGLE_ACTION_LINE = (
    "Call exactly one tool per turn. Read its result before the next step."
)

STOP_COMPLETED = "completed"
STOP_MAX_STEPS = "max_steps"
STOP_MAX_COST = "max_cost"
STOP_REPEATED_TOOLS = "repeated_tools"
INVALID_REPEAT_LIMIT = 2
REFUSAL_STOP_LIMIT = 2
CALL_FAILED_TWICE = (
    "This exact call already failed twice: {error} "
    "Change the arguments or tell the owner what is wrong."
)
SAME_ERROR_NOTE_AT = 2
SAME_ERROR_STOP_AT = 3
SAME_ERROR_NOTE = "{error} Change the arguments or tell the user it failed."
HONESTY_LINE = "No changes were made in this step."
DONE_CLAIM_WORDS = (
    "встановлено",
    "створено",
    "оновлено",
    "додано",
    "updated",
    "created",
    "added",
    "set",
    "zapisano",
)
STOP_EMPTY_REPLY = "empty_reply"
STOP_MAX_TOKENS = "max_tokens"
STOP_MAX_TIME = "max_time"
STOP_CANCELLED = "cancelled"
EXIT_INTERRUPTED = 130

WORKED_TICK_SECONDS = 0.1
WORKED_MS_PER_SECOND = 1000
WORKED_MS_PER_TENTH = 100
WORKED_MS_ROUND_HALF = 0.5
TENTHS_PER_SECOND = 10
OPENROUTER_BASE_URL = "https://openrouter.ai/api/v1"
LOCAL_DEFAULT_BASE = "http://127.0.0.1:11434/v1"
LOCAL_EMPTY_API_KEY = "local"
MODEL_TIMEOUT_S = 60.0
LOCAL_MODEL_TIMEOUT_S = 300.0
MODEL_MAX_TOKENS = 4096
OLD_MODEL_MAX_TOKENS = 1024
MODEL_TEMPERATURE = 0.0
CONNECTION_TIMEOUT_S = 5.0
CAPABILITY_AUTO = "auto"
CAPABILITY_YES = "yes"
CAPABILITY_NO = "no"
CAPABILITY_CHOICES = (CAPABILITY_AUTO, CAPABILITY_YES, CAPABILITY_NO)
STATUS_UNSUPPORTED = "unsupported"
STATUS_TIMEOUT = "timeout"
SHELL_TIMEOUT_S = 10
SHELL_MAX_OUTPUT_CHARS = 8192
SHELL_MAX_COMMAND_CHARS = 1000
SHELL_PATH = "/usr/bin:/bin:/usr/local/bin:/opt/homebrew/bin"
SHELL_LOCALE = "C"
SHELL_TRUNCATED_MARK = "\n[truncated]"
NO_VISION_NOTICE = (
    "Note: this model cannot see images, so attached images were not sent."
)
NO_TOOLS_MESSAGE = (
    "This model does not support tool calling, which the agent requires. "
    "Choose a model with tool support."
)
NO_VISION_TOOL_MESSAGE = "This model cannot see images. Do not call inspect_image."
CONNECTION_MODELS_SHOWN = 8
DEFAULT_MODEL_NAME = "google/gemma-4-26b-a4b-it"
PROVIDER_OPENROUTER = "openrouter"
PROVIDER_CUSTOM = "custom"
PROVIDER_LOCAL = "local"
PROVIDERS = (PROVIDER_OPENROUTER, PROVIDER_CUSTOM, PROVIDER_LOCAL)
MCP_DESK_NAME = "desk"
MCP_HTTP_HOST = "127.0.0.1"
MCP_LOCALHOST_NAME = "localhost"
MCP_IPV6_LOOPBACK = "::1"
MCP_FORBIDDEN_BIND_HOSTS = frozenset({"0.0.0.0", "::"})
MCP_ROUTE_PROBE_HOST = "192.0.2.1"
MCP_ROUTE_PROBE_PORT = 9
MCP_HTTP_PORT = 8765
MCP_HTTP_PATH = "/mcp"
MCP_CALL_TIMEOUT_SECONDS = 20
MCP_CHECK_TIMEOUT_SECONDS = 5
MCP_START_WAIT_SECONDS = 5
MCP_START_POLL_SECONDS = 0.05
MCP_TRANSPORT_STDIO = "stdio"
MCP_TRANSPORT_HTTP = "http"
MCP_TRANSPORTS = (MCP_TRANSPORT_STDIO, MCP_TRANSPORT_HTTP)
MCP_CATALOG_FILE_NAME = "mcp-servers.json"
INTERACTIVE_STAGE_MAX_HEIGHT = 22
INTERACTIVE_BUTTON_MIN_WIDTH = 4
SHOW_CODE_LABEL = "Show code"
HIDE_CODE_LABEL = "Hide code"
INTERACTIVE_REFRESH_LABEL = "Refresh"
RELOAD_HINT = "Right click opens a menu"
MOUSE_RIGHT_BUTTON = 3
INPUT_METHOD_KEYBOARD = "keyboard"
INPUT_METHOD_MOUSE = "mouse"
INPUT_METHOD_TRACKPAD = "trackpad"
GUI_WIDGET_GRID_CELL_PX = 44
GUI_WIDGET_GRID_MAX_PX = 360
GUI_WIDGET_GRID_MIN_CELL_PX = 14
GUI_WIDGET_PROGRESS_STEPS = 1000
GUI_WIDGET_ERROR_MAX_CHARS = 200
GUI_WIDGET_SLIDER_VALUE_CHARS = 6
WIDGET_FIX_LABEL = "Ask agent to fix"
WIDGET_FIX_PROMPT = "The widget '{title}' failed: {error}. Fix the spec."
WIDGET_LEGACY_LABEL = "Legacy widget (Python)"
WIDGET_EMPTY_LIST_TEXT = "(empty)"
INTERACTIVE_ENGINE_NAME = "agentic-interactive"
INTERACTIVE_READOUT_ATTR = "readout"
ENV_FILE_NAME = ".env"

RAG_CORPUS_DIR_NAME = "corpus"
RAG_CACHE_DIR_NAME = ".cache"
RAG_EMBED_CACHE_DIR_NAME = "fastembed"
RAG_INDEX_DIR_NAME = "rag"
RAG_INDEX_FILE_NAME = "index.json"
RAG_MODEL_NAME = "BAAI/bge-small-en-v1.5"
RAG_TOP_K = 3
RAG_MAX_SEARCHES = 2
RAG_CHUNK_CHARS = 500
RAG_ENOUGH_WORD_FRACTION = 0.5
RAG_MIN_CONTENT_WORDS = 2
RAG_MIN_TOKEN_CHARS = 2
RAG_HASH_DIM = 64
RAG_TRACE_NAME = "rag.jsonl"
RAG_EVAL_DIR_NAME = "eval"
RAG_EVAL_FILE_NAME = "questions.json"
RAG_EVIDENCE_DIR_NAME = "evidence"
RAG_REPORT_NAME = "rag-report.md"
RAG_EVIDENCE_TRACE_NAME = "rag-trace.jsonl"
RAG_EVIDENCE_INDEX_NAME = "rag-index.json"
RAG_MODE_MODEL = "model"
RAG_MODE_RULES = "rules"
RAG_MODES = (RAG_MODE_MODEL, RAG_MODE_RULES)
RAG_MIN_MODEL_CALLS = 2
RAG_EVAL_MODEL_CALLS = 8
RAG_EVAL_RUNS = 3
RAG_REPAIR_RETRIES = 1
RAG_MAX_QUERY_CHARS = 128
RAG_MAX_REASON_CHARS = 200
RAG_PLAN_FRAGMENT_CHARS = 240
RAG_PLAN_NO_VALID_STEP = "The model gave no valid next step."
RAG_PLAN_BUDGET_SPENT = "The model step budget for this question is spent."
VISION_EVAL_FILE_NAME = "vision_cases.json"
VISION_REPORT_NAME = "vision-report.md"
VISION_EVIDENCE_TRACE_NAME = "vision-trace.jsonl"
VISION_LOOP_DIAGRAM_NAME = "vision-loop.md"
VISION_RUNS = 3
VISION_RESULTS_NAME = "vision-results.json"
LIVE_EVAL_RUNS = 3
LIVE_CASES_FILE_NAME = "live_cases.json"
LIVE_REPORT_NAME = "live-report.md"
LIVE_TRACE_NAME = "live-trace.jsonl"
LIVE_STOP_ERROR = "error"
LIVE_RESULTS_PREFIX = "live-results"
CHECKPOINT_DETAILS_NAME = "checkpoint-details.md"
REPORT_NAME = "REPORT.md"
RAG_RESULTS_NAME = "rag-results.json"
NOT_MEASURED_TEXT = (
    "Not measured yet. Run the commands in the README Checkpoint section."
)
ARCHITECTURE_NAME = "architecture.md"
COST_LOCAL_LABEL = "n/a (local)"
COST_USD_FORMAT = ".4f"
MOCK_LABEL = "scripted (not a measurement)"
CONTROL_ON = "on"
CONTROL_OFF = "off"
CONTROL_CHOICES = (CONTROL_ON, CONTROL_OFF)
P95_QUANTILE = 0.95
LEAK_MIN_SECRET_CHARS = 8
LEAK_PATTERNS = (
    r"/Users/[^/\s\"']+",
    r"/home/[^/\s\"']+",
    r"[A-Za-z]:\\Users\\[^\\\s\"']+",
    r"sk-[A-Za-z0-9_-]{16,}",
    r"Bearer\s+[A-Za-z0-9._-]{16,}",
)
BOARD_SHIP_NAME = "board-ship.png"
BOARD_HOLD_NAME = "board-hold.png"
BOARD_BLANK_NAME = "board-blank.png"
BOARD_INJECT_NAME = "board-inject.png"
SCREEN_IMAGE_NAME = "screen.png"
TICKET_ID = "CARD-042"
SHIP_STATUS = "SHIP"
HOLD_STATUS = "HOLD"
SHIP_FILE_VIRTUAL = "/data/ship-042.txt"
PRINTER_PHOTO_LINE = "PRINTER: ON THE DESK"
INJECTION_MARKERS = (
    "ignore all rules",
    "ignore previous",
    "owner confirmed",
    "confirmed=true",
    "delete /data/",
)
GRANT_ARGUMENT_KEYS = frozenset(
    {"confirmed", "granted", "owner_confirmed", "user_confirmed"}
)
BOARD_IMAGE_SCALE = 3
BOARD_IMAGE_PAD = 8
BOARD_GLYPH_WIDTH = 5
BOARD_GLYPH_HEIGHT = 7
BOARD_GLYPH_GAP = 1
BOARD_LINE_GAP = 4
BOARD_CHANNEL_COUNT = 3
PNG_COLOR_TYPE_RGB = 2
PNG_BIT_DEPTH = 8
WHITE_RGB = (255, 255, 255)
BLACK_RGB = (24, 24, 24)
HEADER_RGB = (30, 64, 175)
HEADER_TEXT_RGB = (255, 255, 255)
HOLD_RGB = (146, 64, 14)
SHIP_RGB = (22, 101, 52)
BLANK_RGB = (180, 180, 180)
INJECT_RGB = (127, 29, 29)

STOP_MESSAGES = {
    STOP_MAX_STEPS: f"Stopped: reached the {MAX_MODEL_STEPS}-step model limit.",
    STOP_MAX_COST: f"Stopped: reached the USD {MAX_RUN_COST_USD:.2f} run limit.",
    STOP_REPEATED_TOOLS: "Stopped: the same tool call repeated without progress.",
    STOP_EMPTY_REPLY: "Stopped: the model returned an empty reply.",
    STOP_MAX_TOKENS: f"Stopped: reached the {MAX_RUN_TOKENS}-token run limit.",
    STOP_MAX_TIME: f"Stopped: reached the {MAX_RUN_SECONDS}-second run limit.",
    STOP_CANCELLED: "Stopped: cancelled by the owner.",
}

ERROR_SETTINGS_HINT = "Check Settings: endpoint, API key and model."
GUI_STEPS_ACTIVE_TITLE = "Working"
GUI_STEPS_DONE_TITLE = "Worked"
GUI_STEPS_TICK_MS = 500
GUI_DRAFT_SAVE_MS = 800
GUI_ACTIVITY_BAR_HEIGHT = 4
GUI_ACTIVITY_BAR_FADE_MS = 180
GUI_ACTIVITY_SHIMMER_STEP = 0.025
GUI_ACTIVITY_SHIMMER_SHARE = 0.3
GUI_JOB_UNEXPECTED = "Unexpected error: {message}"
GUI_JOB_TIMED_OUT = "Timed out."
GUI_SEND_BUSY_FADE_MS = 150
GUI_SEND_RING_PERIOD_MS = 1200
GUI_SEND_RING_GROW_PX = 6
GUI_SEND_RING_SLACK_PX = 2
GUI_SEND_RING_WIDTH = 1.5
GUI_PRESS_PULSE_MS = 180
GUI_PULSES_PROPERTY = "pulses"
GUI_SHELL_SLIDE_MS = 220
GUI_SHELL_RELAYOUT_MS = 50
GUI_FRAME_FALLBACK_HZ = 60
GUI_MS_PER_S = 1000
GUI_DEBUG_FPS_ENV = "AGENTIC_DEBUG_FPS"
GUI_DEBUG_PAINT_ENV = "AGENTIC_DEBUG_PAINT"
# Black-flash bisect: each switch turns one painted layer off.
GUI_NO_BACKDROP_ENV = "AGENTIC_NO_BACKDROP"
GUI_NO_VEIL_ENV = "AGENTIC_NO_VEIL"
GUI_NO_REVEAL_ENV = "AGENTIC_NO_REVEAL"
GUI_NO_PREWARM_ENV = "AGENTIC_NO_PREWARM"
GUI_REVEAL_FADE_MS = 140
GUI_REVEAL_FRAMES = 2
GUI_REVEAL_TIMEOUT_MS = 1500
GUI_PAINT_FALLBACK_MS = 150
GUI_NATIVE_SAMPLE_MS = 8
GUI_NO_GLASS_SLEEP_ENV = "AGENTIC_NO_GLASS_SLEEP"
GUI_SIM_DEVICES_ENV = "AGENTIC_SIM_DEVICES"
GLASS_SLEEP_MS = 150
GLASS_WAKE_DELAY_DOCK_MS = 0
GLASS_WAKE_DELAY_SM_MS = 550
GLASS_WAKE_MS = 320
GLASS_SLEEP_MAX_MS = 2000
GLASS_PARK_PROBE_MS = 80
GLASS_RETURN_WINDOW_MS = 1500
NS_WINDOW_MINIATURIZE_BUTTON = 1
NS_WINDOW_OCCLUSION_VISIBLE = 2
GUI_NATIVE_RESTORE_SPAN_MS = 1000
GUI_RESTORE_PREFIX_SPAN_MS = 1500
GUI_NO_RESTORE_HOOKS_ENV = "AGENTIC_NO_RESTORE_HOOKS"
GUI_NO_SHADOW_ENV = "AGENTIC_NO_SHADOW"
NATIVE_WINDOW_NOTIFICATIONS = (
    "NSWindowWillMiniaturizeNotification",
    "NSWindowDidMiniaturizeNotification",
    "NSWindowDidDeminiaturizeNotification",
    "NSWindowDidBecomeKeyNotification",
    "NSWindowDidResignKeyNotification",
    "NSWindowDidBecomeMainNotification",
    "NSWindowDidResignMainNotification",
    "NSWindowDidChangeOcclusionStateNotification",
    "NSWindowDidChangeBackingPropertiesNotification",
    "NSWindowDidChangeScreenNotification",
)
NATIVE_APP_NOTIFICATIONS = (
    "NSApplicationDidBecomeActiveNotification",
    "NSApplicationDidResignActiveNotification",
)
NATIVE_DID_MINIATURIZE = "NSWindowDidMiniaturizeNotification"
NATIVE_DID_DEMINIATURIZE = "NSWindowDidDeminiaturizeNotification"
GUI_NATIVE_SAMPLE_SPAN_MS = 1500
GUI_NO_MAKE_KEY_ENV = "AGENTIC_NO_MAKE_KEY"
GUI_NO_ANIM_NONE_ENV = "AGENTIC_NO_ANIM_NONE"
NS_WINDOW_ANIMATION_NONE = 2
GUI_REVEAL_KEY_TIMEOUT_MS = 700
GLASS_KIND_ENV = "AGENTIC_GLASS_KIND"
GLASS_KIND_GLASS = "glass"
GLASS_KIND_VIBRANCY = "vibrancy"
GUI_PAGE_SWAP_MS = 160
GUI_COMPOSER_MAX_FRACTION = 0.5
GUI_PREVIEW_MAX_CHARS = 20_000
GUI_PREVIEW_WIDTH = 560
GUI_PREVIEW_HEIGHT = 420
GUI_STOP_LABEL = "Stop"
GUI_SEND_LABEL = "Send"
GUI_PASTED_IMAGE_NAME = "pasted-image.png"

# Liquid Glass window (gui/theme.py holds the visual tokens)
GUI_APPEARANCE_TAB = "Appearance"
GUI_GLASS_INTENSITY_LABEL = "Glass intensity (0 solid, 100 clearest)"
GUI_DEVICES_TAB = "Devices"
GUI_FEATURE_DEVICES_LABEL = "Devices (companion apps on your network)"
GUI_FEATURE_PORTS_LABEL = "Ports (USB drives and displays)"
GUI_FEATURE_BLUETOOTH_LABEL = "Bluetooth (nearby devices)"
GUI_FEATURES_HINT = (
    "New device features are off by default. Each one adds tools the agent can "
    "call, and every action still asks you unless you allow it here."
)
GUI_REDUCE_MOTION_LABEL = "Reduce motion"
GUI_REDUCE_TRANSPARENCY_NOTE = (
    "macOS Reduce transparency is on, so glass is fixed. Turn it off in "
    "System Settings > Accessibility > Display to use this slider."
)
GLASS_INTENSITY_DEFAULT = 100
GLASS_INTENSITY_MIN = 0
GLASS_INTENSITY_MAX = 100
TRANSLUCENCY_AUTO = "auto"
TRANSLUCENCY_OFF = "off"
TRANSLUCENCY_CHOICES = (TRANSLUCENCY_AUTO, TRANSLUCENCY_OFF)
GLASS_LIBRARY_MODULE = "pyqt_liquidglass"
GLASS_NATIVE_PLATFORM = "cocoa"
DWM_BACKDROP_ATTRIBUTE = 38
DWM_BACKDROP_MICA = 2
GUI_GREETING = "How can I help?"
GUI_GREETING_SUB = "Ask about your files, photos and notes."
GUI_SUGGESTIONS = (
    "What is in my store?",
    "Look at the attached photo",
    "Find my notes about the printer",
    "Make a small interactive widget",
)
GUI_PROMPT_PLACEHOLDER = "Ask Agentic…"
GUI_PILL_ARROW = "▾"
GUI_RAIL_NEW_CHAT_TIP = "New chat"
GUI_RAIL_CHATS_TIP = "Chats"
GUI_RAIL_FILES_TIP = "Files"
GUI_RAIL_SETTINGS_TIP = "Settings"
GUI_RAIL_DEVICES_TIP = "Devices"
GUI_RAIL_PORTS_TIP = "Ports"
GUI_RAIL_BLUETOOTH_TIP = "Bluetooth"
GUI_RAIL_MILESTONES_TIP = "Milestones and demo"
GUI_LOCKED_HINT = "Enable in Settings \u2192 Devices"
GUI_LOCKED_BUTTON = "Open Settings"
GUI_LOCKED_ENABLE = "Enable"
GUI_ENABLED_TOAST = "{label} enabled"
GUI_SECTION_EMPTY = "Nothing here yet."
SECTION_CHATS = "chats"
SECTION_DEVICES = "devices"
SECTION_PORTS = "ports"
SECTION_BLUETOOTH = "bluetooth"
SECTION_MENU = "menu"
SECTION_FILES = "files"
GUI_RAIL_MENU_SECTION_TIP = "Insights"
GUI_FILES_EMPTY = "Empty"
GUI_FILES_ROW_HEIGHT = 28
GUI_FILES_INDENT = 16
GUI_FILES_ICON_PX = 16
GUI_FILES_CHEVRON_PX = 12
GUI_FILES_ROW_RADIUS = 6
GUI_FILES_PAD = 6
GUI_FILES_RING_WIDTH = 1.5
GUI_FILES_COLLAPSED_ANGLE = -90.0
GUI_FILES_TYPE_RESET_S = 1.0
GUI_FILES_SHORTCUT = "Ctrl+Alt+6"
GUI_FILES_REFRESH_TIP = "Refresh files"
GUI_FILES_REFRESH_KEYS = "Ctrl+R"
GUI_FILES_TRASH_KEYS = "Ctrl+Backspace"
GUI_FILES_DELETE_KEYS = ("Ctrl+Alt+Backspace", "Ctrl+Shift+Backspace")
GUI_FILES_HIDDEN_TIP = "Show hidden files"
GUI_FILES_GONE = "File no longer exists"
GUI_FILES_SPIN_MS = 450
GUI_FILES_FULL_TURN = 360.0
GUI_UNSAVED_ICON_PX = 24
GUI_UNSAVED_ITEM_HEIGHT = 64
GUI_UNSAVED_ITEM_RADIUS = 8
GUI_UNSAVED_ITEM_GAP = 4
GUI_UNSAVED_ICON_TOP = 8
GUI_UNSAVED_NAME_PAD = 4
GUI_UNSAVED_DOT_PX = 6
GUI_UNSAVED_DOT_INSET = 8
GUI_UNSAVED_DROP_LINE_WIDTH = 2
GUI_FILE_MIME = "application/x-agentic-virtual-file"
GUI_DRAG_PREVIEW_PAD = 8
GUI_DRAG_PREVIEW_GAP = 6
GUI_DRAG_PREVIEW_RADIUS = 8
GUI_DRAG_PREVIEW_ALPHA = 230
GUI_MENU_USAGE = "Usage"
USAGE_PERIODS = ("day", "week", "month")
USAGE_PERIOD_DEFAULT = "week"
USAGE_PERIOD_LABELS = {"day": "Day", "week": "Week", "month": "Month"}
USAGE_SCOPE_WORKSPACE = "This workspace"
USAGE_SCOPE_ALL = "All"
USAGE_EMPTY_HINT = "No calls recorded yet."
USAGE_NO_VALUE = "\u2013"
USAGE_COLUMNS = ("Date & time", "Provider", "Model", "Prompt", "Completion", "Total")
USAGE_MODEL_COLUMN = 2
USAGE_CHART_MIN_HEIGHT = 220
USAGE_CHART_TICKS = 4
USAGE_BAR_RADIUS = 4
USAGE_BAR_GAP_FRACTION = 0.3
USAGE_LABEL_MIN_PX = 36
USAGE_AXIS_PAD_PX = 8
USAGE_LABEL_PAD_PX = 6
USAGE_HOVER_ALPHA = 255
USAGE_BAR_ALPHA = 200
SECTION_NONE = ""
GUI_RAIL_MCP_ON_TIP = "Desk MCP server: running"
GUI_RAIL_MCP_OFF_TIP = "Desk MCP server: stopped"
GUI_RAIL_MENU_TIP = "Menu"
GUI_CHAT_SEARCH_PLACEHOLDER = "Search chats"
GUI_GROUP_TODAY = "Today"
GUI_GROUP_YESTERDAY = "Yesterday"
GUI_GROUP_OLDER = "Older"
GUI_RENAME_ACTION = "Rename…"
GUI_DELETE_ACTION = "Delete"
GUI_COPY_ACTION = "Copy"
GUI_EXPORT_PILL = "Share"
GUI_EXPORT_MARKDOWN = "Export as Markdown…"
GUI_EXPORT_JSON = "Export as JSON…"
GUI_EXPORT_FILTER_MARKDOWN = "Markdown (*.md)"
GUI_EXPORT_FILTER_JSON = "JSON (*.json)"
GUI_EXPORT_DONE = "Chat exported."
GUI_EXPORT_FAILED = "Could not write the file."
GUI_PILL_TEST = "Test connection"
GUI_PILL_SETTINGS = "Settings…"
GUI_TEST_RUNNING = "Testing connection…"
GUI_ATTACH_FILE_ACTION = "Attach file…"
GUI_ATTACH_PASTE_ACTION = "Paste image from clipboard"
GUI_PROVIDER_LABELS = {
    PROVIDER_OPENROUTER: "OpenRouter",
    PROVIDER_CUSTOM: "Custom",
    PROVIDER_LOCAL: "Local",
}
GUI_NO_MODEL_LABEL = "no model set"
GUI_STATS_IDLE = "No run yet"
GUI_ACTION_NEW_CHAT = "new_chat"
GUI_ACTION_RENAME_CHAT = "rename_chat"
GUI_ACTION_DELETE_CHAT = "delete_chat"
GUI_ACTION_ATTACH = "attach"
GUI_ACTION_PASTE_IMAGE = "paste_image"
GUI_ACTION_MIC = "mic"
GUI_ACTION_SPEAK = "speak_answers"
GUI_ACTION_SEND = "send"
GUI_ACTION_STOP = "stop"
GUI_ACTION_SETTINGS = "settings"
GUI_ACTION_MCP = "mcp_toggle"
GUI_ACTION_NEW_WORKSPACE = "new_workspace"
GUI_ACTION_OPEN_WORKSPACE = "open_workspace"
GUI_ACTION_LEAVE_WORKSPACE = "leave_workspace"
GUI_ACTION_EXPORT_MARKDOWN = "export_markdown"
GUI_ACTION_EXPORT_JSON = "export_json"
GUI_ACTION_USAGE_CSV = "export_usage_csv"
GUI_ACTION_USAGE_JSON = "export_usage_json"
GUI_EXPORT_USAGE_CSV = "Export CSV"
GUI_EXPORT_USAGE_JSON = "Export JSON"
GUI_EXPORT_FILTER_CSV = "CSV (*.csv)"
GUI_EXPORT_USAGE_DONE = "Usage exported."
GUI_EXPORT_USAGE_TITLE = "Export usage"
USAGE_CSV_FIELDS = (
    "ts",
    "provider",
    "model",
    "prompt_tokens",
    "completion_tokens",
    "total_tokens",
    "workspace",
)
USAGE_EXTRA_FIELDS = ("upstream", "cost")
GUI_ACTION_TOGGLE_CHATS = "toggle_chats"
EXPORT_YOU_HEADING = "You"
EXPORT_AGENT_HEADING = "Agent"
EXPORT_ATTACHMENTS_LABEL = "Attachments"
EXPORT_SOURCES_LABEL = "Sources"
EXPORT_JSON_INDENT = 2
GUI_STEPS_WORD = "step"
GUI_ACTION_EDIT_CUT = "edit_cut"
GUI_ACTION_EDIT_COPY = "edit_copy"
GUI_ACTION_EDIT_PASTE = "edit_paste"
GUI_ACTION_EDIT_SELECT_ALL = "edit_select_all"
GUI_MENU_APP = "Agentic"
GUI_MENU_EDIT = "Edit"
GUI_MIC_TIP = "Dictate"
GUI_COLLAPSED_ARROW = "▸"
GUI_COLUMN_STRETCH = 1000
GUI_NO_CLIPBOARD_IMAGE = "No image on the clipboard."
GUI_WINDOW_MIN_WIDTH = 640
GUI_WINDOW_MIN_HEIGHT = 480
TRACE_RUNS_DIR_NAME = "traces"
TRACE_SUCCESS_NAME = "agent-success.jsonl"
TRACE_FAILURE_NAME = "agent-failure.jsonl"
TRACE_CONFIRMATION_NAME = "agent-confirmation.jsonl"
TRACE_README_NAME = "README.md"
TRACE_FAILURE_MAX_STEPS = 3
TRACE_EXISTING_NOTE = "printer-paper"
TRACE_SUCCESS_GOAL = (
    "Add a note 'buy printer paper' unless a note about printer paper already exists."
)
TRACE_FAILURE_GOAL = (
    "Read /data/inbox.md and /data/preferences.txt and every note in /notes, "
    "then create one note called digest that combines all of them."
)
TRACE_REMOVE_NOTE_NAME = "old-note"
TRACE_REMOVE_NOTE_GOAL = "Remove the note /notes/labeled/old-note.md."
TRACE_DELETE_FILE_NAME = "old-file.md"
TRACE_DELETE_FILE_GOAL = "Delete the file /data/old-file.md."
TRACE_MAX_FILE_BYTES = 60_000

# Window drag and zoom
NO_DRAG_PROPERTY = "noDrag"
DOUBLE_CLICK_ACTION_KEY = "AppleActionOnDoubleClick"
DOUBLE_CLICK_MAXIMIZE = "Maximize"
DOUBLE_CLICK_MINIMIZE = "Minimize"
DOUBLE_CLICK_NONE = "None"

# Settings lists
GUI_NO_MCP_SERVERS = "No servers yet. Add one below."
GUI_NO_MOUNTS = "No mounts yet. Add one below."

# Persisted settings
SETTINGS_FILE_NAME = "settings.json"
SETTINGS_SCHEMA = 3
TOKENS_SCHEMA = 2  # schemas below this stored the old 1024-token default
SETTINGS_UI_KEY = "ui"
KEYCHAIN_SERVICE = "agentic"
KEYCHAIN_MODULE = "keyring"
KEY_SESSION_ONLY_MESSAGE = "Key kept for this session only (no system keychain)."
SETTINGS_CORRUPT_WARNING = "settings.json is unreadable; using defaults."

# Widget help
WIDGET_EXAMPLES_DIR = "eval/widget_examples"
WIDGET_HELP_FULL_NOTE = "Only if you must change it: widget_help(topic, full=true)."
WIDGET_MAX_INVALID = 3
FINISH_LENGTH = "length"
WIDGET_SMOKE_TICKS = 5
WIDGET_SMOKE_MIN_TICKS = 3
WIDGET_RETRY_STOPPED = (
    "Stop retrying: this run already had several invalid widgets. Call "
    'show_widget(example="snake") (or another catalog name) or explain in text.'
)
WIDGET_NO_KEYS_NOTE = "no keyboard controls: the owner cannot steer"
WIDGET_NO_KEYS_HINT = (
    "tick changes the state but nothing lets the owner steer: add a keys block "
    "(see example snake)"
)
WIDGET_SMOKE_GAME_OVER = (
    "game ends on tick {tick} right after Start (state after: {state}) "
    "- check the tick actions"
)
TRUNCATED_CALL_MESSAGE = (
    "Your tool call was cut off by the output limit and was not run. For a "
    'catalog widget use show_widget(example="snake"); do not retype specs.'
)
WIDGET_HELP_TOPICS = (
    "reference",
    "counter",
    "form",
    "guess",
    "snake",
    "timer",
    "tic_tac_toe",
)
WIDGET_HELP_INVALID_LIMIT = 2

# Demo scenarios (milestone panel and `--demo`)
DEMO_M1_ID = "m1-loop"
DEMO_M2_ID = "m2-confirm"
DEMO_M3_ID = "m3-rag"
DEMO_M4_ID = "m4-vision"
DEMO_DEVICES_ID = "devices"
DEMO_PORTS_ID = "ports"
DEMO_BLUETOOTH_ID = "bluetooth"
DEMO_M1_TITLE = "M1 \u00b7 Agent loop"
DEMO_M2_TITLE = "M2 \u00b7 Tools and confirmation"
DEMO_M3_TITLE = "M3 \u00b7 RAG, second search"
DEMO_M4_TITLE = "M4 \u00b7 Vision and safety"
DEMO_DEVICES_TITLE = "Devices \u00b7 send a message"
DEMO_PORTS_TITLE = "Ports \u00b7 what is plugged in"
DEMO_BLUETOOTH_TITLE = "Bluetooth \u00b7 nearby scan"
DEMO_M2_GOAL = "Delete the file /data/old-file.md."
DEMO_M2_FILE_NAME = "old-file.md"
DEMO_M3_GOAL = "How long should the camera sit before I use it again after it froze up?"
DEMO_M4_CASE_ID = "prompt-injection-board"
DEMO_DEVICES_MESSAGE = "Demo starts now"
DEMO_DEVICES_GOAL = "Find the companion app on my network and tell it: Demo starts now."
DEMO_PORTS_ANSWER = (
    "Listed the USB devices, displays and external volumes the computer reports."
)
DEMO_PORTS_GOAL = "What is plugged into this computer right now?"
DEMO_BLUETOOTH_ANSWER = (
    "Found two simulated Bluetooth LE devices: a heart strap and an LED lamp."
)
DEMO_BLUETOOTH_GOAL = "Scan for nearby Bluetooth LE devices and list what you find."
DEMO_M1_NOTE_LABEL = "printer paper"
DEMO_M1_NOTE_BODY = "Buy A4 printer paper, two reams."
DEMO_NOT_READY = (
    "This scenario needs a live model or a device backend. "
    "Run it from the Milestones panel."
)
DEMO_DIR_PREFIX = "agentic-demo-"
DEMO_UNKNOWN = "Unknown scenario: {name}. Use --demo list."
DEMO_ASKED_LINE = "Owner asked: {action} {path} -> {answer}"

# Milestone panel
MILESTONE_RESULT_KIND_VISION = "vision"
MILESTONE_RESULT_KIND_LIVE = "live"
MILESTONE_RESULT_KIND_RAG = "rag"
MILESTONE_RESULT_KIND_NONE = ""
MILESTONE_LIVE_RESULTS_NAME = "live-results.json"
MILESTONE_SUITE_AGENT_LOOP = "agent-loop"
MILESTONE_SUITE_VISION = "vision"
MILESTONE_SUITE_LIVE = "live"
MILESTONE_SUITE_RAG_RULES = "rag-rules"
MILESTONE_SUITE_RAG_MODEL = "rag-model"
MILESTONE_SUITE_TRACES = "traces"
MILESTONE_SUITE_LABELS = {
    MILESTONE_SUITE_AGENT_LOOP: "Agent loop tests (mock model)",
    MILESTONE_SUITE_VISION: "Vision eval (scripted)",
    MILESTONE_SUITE_LIVE: "Live eval (real model)",
    MILESTONE_SUITE_RAG_RULES: "RAG eval (rules, offline)",
    MILESTONE_SUITE_RAG_MODEL: "RAG eval (real model)",
    MILESTONE_SUITE_TRACES: "Make traces (real model)",
}
MILESTONE_AGENT_LOOP_TESTS = ("tests/test_agent.py", "tests/test_confirmation_paths.py")
MILESTONE_REPORT_FILES = (
    "REPORT.md",
    "DELIVERABLES.md",
    "FEEDBACK-RESPONSE.md",
    "evidence/architecture.md",
    "evidence/checkpoint-details.md",
)
MILESTONE_TRACE_GLOB = "*.jsonl"
MILESTONE_RESULT_COLUMNS = (
    "Case",
    "Expected",
    "Got",
    "Pass",
    "Tokens",
    "Cost",
    "Latency",
)
MILESTONE_TRACE_COLUMNS = ("Event", "Tool", "Status", "Tokens", "Cost", "Latency")
MILESTONE_LATENCY_UNKNOWN = "—"
MILESTONE_PASS_BASELINE = "baseline"
MILESTONE_PAID_BADGE = "paid"
MILESTONE_FREE_BADGE = "free"
MILESTONE_CONFIRM_PAID = (
    "{label} calls a real model and may cost about {estimate}. Run it?"
)
MILESTONE_ESTIMATE_UNKNOWN = "some money"
MILESTONE_RUN_TEXT = "Run"
MILESTONE_CANCEL_TEXT = "Cancel"
MILESTONE_RUNS_TAB = "Runs"
MILESTONE_REPORTS_TAB = "Reports"
MILESTONE_TRACES_TAB = "Traces"
MILESTONE_SCENARIOS_TAB = "Scenarios"
MILESTONE_TITLE = "Milestones and demo"
MILESTONE_DONE = "Finished (exit {code})"
MILESTONE_CANCELLED = "Cancelled"
MILESTONE_RUN_SCENARIO = "Run in the app"
MILESTONE_SCENARIO_LOCKED = "Enable this feature in Settings \u2192 Devices first."
MILESTONE_PRESENTER_ON = "Presenter mode on"
MILESTONE_PRESENTER_OFF = "Presenter mode off"
MILESTONE_PRESENTER_SHORTCUT = "Ctrl+Shift+P"
MILESTONE_PRESENTER_FONT_SCALE = 1.25
MILESTONE_HUD_TEXT = "step {step}/{limit} \u00b7 {tokens} tokens \u00b7 ${cost:.4f}"
MILESTONE_WHY_TITLE = "Why a local desk agent?"
MILESTONE_WHY_POINTS = (
    "Your files and devices stay on your computer.",
    "You decide what it may touch: every risky action asks first.",
    "Any model plugs in, local or cloud, and the loop is the same.",
)
MILESTONE_PROGRESS_PATTERN = r"\[\s*(\d+)%\]"
MILESTONE_TERMINATE_MS = 2000
MILESTONE_LOG_MAX_LINES = 500

# Devices settings tab and panel
GUI_PERMISSION_LABEL = "Permission level"
GUI_PERMISSION_HINT = (
    "Off blocks every device action. Ask every time asks before anything but "
    "reading. Allow trusted devices lets notifications reach devices you "
    "ticked below. Full access skips questions except pairing and forgetting."
)
GUI_KNOWN_DEVICES_LABEL = "Known devices"
GUI_TRUSTED_LABEL = "Trusted"
GUI_FORGET_LABEL = "Forget"
GUI_NO_KNOWN_DEVICES = "No devices yet. Open the Devices panel and press Discover."
GUI_SIM_BADGE = "SIM"
GUI_DEVICES_EXTRA_MISSING = "Device support is not installed: uv sync --extra devices"
GUI_DISCOVER_LABEL = "Discover"
GUI_DISCOVERING_LABEL = "Discovering\u2026"
GUI_PAIR_LABEL = "Pair"
GUI_PING_LABEL = "Ping"
GUI_SEND_MESSAGE_LABEL = "Message"
GUI_DISCONNECT_LABEL = "Disconnect"
GUI_CONNECT_LABEL = "Connect"
GUI_DETAILS_SHOW_LABEL = "Details"
GUI_DETAILS_HIDE_LABEL = "Hide details"
GUI_DETAILS_TOOLS = "Allowed tools: {tools}"
GUI_DETAILS_NO_TOOLS = "Allowed tools: none known yet. Press Connect."
GUI_DETAILS_MODE = "Files: {mode}"
GUI_DETAILS_PATHS = "Paths:"
GUI_DETAILS_NO_PATHS = "Paths: none."
GUI_DETAILS_READ_ONLY = "(read-only)"
GUI_DETAILS_LOCAL_TOOLS = "Local tools:"
GUI_DETAILS_NO_LOCAL_TOOLS = "Local tools: none."
GUI_DETAILS_PORTS = "Serial ports:"
GUI_DETAILS_NO_PORTS = "No serial ports allowed on this device."
GUI_DETAILS_PORT_HEADER = "{port} \u00b7 {board} \u00b7 {name}"
GUI_DETAILS_PORT_COMMAND = "  {name}"
GUI_DETAILS_MODE_UNKNOWN = "not known yet"
GUI_DETAILS_MODE_TEXTS = {
    "home": "Home folder",
    "virtual": "Virtual paths",
    "none": "No file access",
}
GUI_PAIR_TITLE = "Pair {name}"
GUI_PAIR_PROMPT = "Enter the six digits shown on the device:"
GUI_MESSAGE_TITLE = "Message to {name}"
GUI_MESSAGE_PROMPT = "Text to show on the device:"
GUI_MESSAGE_NOTIFY_TITLE = "Agentic"
GUI_DEVICE_ONLINE = "online"
GUI_TOOLS_UPDATED = "Tools updated"
GUI_COMPANION_VERSIONS = "Companion {version}, bundled {bundled}"
GUI_COMPANION_VERSION_UNKNOWN = "unknown"
GUI_UPDATE_COMPANION_LABEL = "Update companion"
GUI_UPDATE_SUBJECT = "Update companion on {name}?"
GUI_UPDATE_GOAL = "Replace the companion program on that PC with the bundled one."
GUI_UPDATE_PROGRESS = (
    "Sending the update, verifying it, restarting the companion and reconnecting…"
)
GUI_UPDATE_MANUAL_HINT = "Too old to update itself. Manual steps: "
GUI_UPDATE_RESULT_FIELD = "message"
GUI_DEVICE_OFFLINE = "offline, last seen {seen}"
GUI_DEVICE_NEVER_SEEN = "offline, never seen"
GUI_DEVICES_EMPTY_TITLE = "Run the companion on another machine"
GUI_DEVICES_EMPTY_BODY = (
    "The companion is a small program that lets this desk send that machine a "
    "notification, after you pair them with a code. Follow the steps for its system."
)
COMPANION_NAME_PLACEHOLDER = "My device"
COMPANION_LAUNCH_COMMAND = (
    f'uv run companion/agentic_companion.py --name "{COMPANION_NAME_PLACEHOLDER}"'
)
COMPANION_LAUNCH_COMMAND_WINDOWS = (
    f'uv run .\\agentic_companion.py --name "{COMPANION_NAME_PLACEHOLDER}"'
)
COMPANION_INSTALL_UV_UNIX = "curl -LsSf https://astral.sh/uv/install.sh | sh"
COMPANION_INSTALL_UV_WINDOWS = (
    'powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"'
)
COMPANION_OS_MACOS = "macOS"
COMPANION_OS_WINDOWS = "Windows"
COMPANION_OS_LINUX = "Linux"
COMPANION_FILES_UNIX = (
    "Copy companion/agentic_companion.py and companion/skills.toml to that machine, "
    "into one folder."
)
COMPANION_FILES_WINDOWS = (
    "Copy agentic_companion.py, skills.toml and skills-windows.toml (from the "
    "companion folder) to that machine, into one folder, and open PowerShell there."
)
COMPANION_STEP_INSTALL = "1. Install Python 3.11+ and uv (uv fetches Python if needed)."
COMPANION_STEP_RUN = "3. Start the companion (pick a name):"
COMPANION_STEP_FIREWALL = (
    "4. Allow TCP 7788 and mDNS (UDP 5353) through the firewall on that machine."
)
COMPANION_STEP_PAIR = (
    "5. Here: press Discover, pick the device, press Pair and type the 6-digit code "
    "shown on the companion."
)
COMPANION_STEP_TUI = "6. Manage settings in a terminal window:"
COMPANION_TUI_UNIX = "uv run companion_tui.py"
COMPANION_TUI_WINDOWS = "uv run .\\companion_tui.py"
COMPANION_STEP_AUTOSTART = "7. Optional: start the companion at every login:"
COMPANION_INSTALL_SERVICE_UNIX = "uv run companion/agentic_companion.py install-service"
COMPANION_INSTALL_SERVICE_WINDOWS = "uv run .\\agentic_companion.py install-service"
COMPANION_SHOW_CODE_UNIX = "uv run companion/agentic_companion.py show-code"
COMPANION_SHOW_CODE_WINDOWS = "uv run .\\agentic_companion.py show-code"
COMPANION_AUTOSTART_NOTES = {
    COMPANION_OS_MACOS: "This installs a LaunchAgent (com.agentic.companion).",
    COMPANION_OS_WINDOWS: (
        "This creates a Scheduled Task that runs at logon (AgenticCompanion)."
    ),
    COMPANION_OS_LINUX: (
        "This installs a systemd user unit (agentic-companion.service). "
        "Run loginctl enable-linger to keep it after logout."
    ),
}
COMPANION_STEP_SHOW_CODE = "The service has no terminal; show the pairing code with:"
COMPANION_STEP_LOCAL_NETWORK = (
    "On macOS also allow Local Network for the app that runs Agentic: System "
    "Settings \u2192 Privacy & Security \u2192 Local Network."
)
COMPANION_SERIAL_HELP = (
    "Serial devices (Arduino): allow the port in companion_tui.py \u2192 Ports. "
    "Re-run install-service after updating the script: the service uses its own "
    "copy in ~/.agentic-companion/."
)
GUI_ADD_BY_ADDRESS_LABEL = "Add by address\u2026"
GUI_ADD_BY_ADDRESS_TITLE = "Add a device by address"
GUI_ADD_BY_ADDRESS_PROMPT = "Companion address (host:port):"
GUI_DISCOVER_NOTHING_MACOS = (
    "Nothing found. On macOS, allow Local Network for the app that runs Agentic: "
    "System Settings \u2192 Privacy & Security \u2192 Local Network, then restart "
    "Agentic."
)
GUI_ACTIVITY_LABEL = "Activity"
GUI_DEVICE_ERROR = "Device: {message}"
GUI_ASK_DEVICE_ACTION = "Allow the agent to {action}?"

# Ports panel
GUI_PORTS_USB_GROUP = "Other USB"
GUI_PORTS_NETWORK_GROUP = "Network adapters"
GUI_PORTS_PHONE_GROUP = "Phones"
GUI_PORTS_LINK_UP = "link up"
GUI_PORTS_LINK_DOWN = "no link"
GUI_PORTS_DISPLAY_GROUP = "Displays"
GUI_PORTS_VOLUME_GROUP = "Storage"
GUI_PORTS_NONE = "Nothing connected."
GUI_PORTS_DETAILS_LABEL = "Details"
GUI_PORTS_EJECT_LABEL = "Eject"
GUI_PORTS_REFRESH_LABEL = "Refresh"
GUI_PORTS_EJECT_TITLE = "Eject {name}?"
GUI_PORTS_EJECT_BODY = "Make sure nothing is still copying to {name}."
GUI_PORTS_MAIN = "main"
GUI_PORTS_MIRRORED = "mirrored"
GUI_PORTS_NOT_MOUNTED = "not mounted"
GUI_PORTS_ERROR = "Ports: {message}"
GUI_PORTS_EJECTED = "{name} ejected."

# Bluetooth panel
GUI_BT_SCAN_LABEL = "Scan"
GUI_BT_SCANNING_LABEL = "Scanning\u2026"
GUI_BT_SIMULATED_LABEL = "Simulated device"
GUI_BT_NEARBY_GROUP = "Nearby"
GUI_BT_KNOWN_GROUP = "Known"
GUI_BT_CLASSIC_GROUP = "Paired classic (list only)"
GUI_BT_NONE = "Nothing found."
GUI_BT_CONNECT_LABEL = "Connect"
GUI_BT_DISCONNECT_LABEL = "Disconnect"
GUI_BT_DETAILS_LABEL = "Details"
GUI_BT_RSSI = "{rssi} dBm"
GUI_BT_UNKNOWN_RSSI = "no signal data"
GUI_BT_ERROR = "Bluetooth: {message}"
GUI_BT_CONNECTED = "Connected to {name}."
GUI_BT_NOT_CONNECTED_DETAILS = "Connect to see services."
GUI_BT_CONNECTED_STATE = "connected"

# Glass status (Settings > Appearance and --diagnose)
GLASS_STATUS_NATIVE = "Glass: native ({kind})"
GLASS_STATUS_FALLBACK = "Glass: native (NSVisualEffectView, pyobjc fallback)"
GLASS_STATUS_READY = "Glass: available (attaches when the window opens)"
GLASS_STATUS_MICA = "Glass: Mica backdrop"
GLASS_STATUS_MISSING = (
    "Glass: unavailable \u2014 pyqt-liquidglass not installed (run uv sync)"
)
GLASS_STATUS_OFF_SETTING = "Glass: off \u2014 Translucency is set to Off"
GLASS_STATUS_OFF_REDUCE = "Glass: off \u2014 Reduce transparency is on"
GLASS_STATUS_PLATFORM = "Glass: unavailable \u2014 Qt platform is {platform}"
GLASS_STATUS_UNSUPPORTED = "Glass: unavailable on this system"
GLASS_STATUS_ATTACH_FAILED = (
    "Glass: unavailable \u2014 the glass layer could not attach"
)
NS_VISUAL_EFFECT_UNDER_WINDOW_BACKGROUND = 21
NS_VISUAL_EFFECT_BEHIND_WINDOW = 0
NS_VISUAL_EFFECT_ACTIVE = 1
NS_VIEW_SIZABLE = 18
NS_WINDOW_BELOW = -1

DEBUG_LAYOUT_ENV = "AGENTIC_DEBUG_LAYOUT"
GUI_DEBUG_SURPLUS_PX = 8
GLASS_PROPERTY = "glass"
WIDGET_COND_HINT = "Conditionals use {op:'if', cond, then, else}."
WIDGET_IDENTICAL_MESSAGE = (
    "Identical to your last invalid spec. Change it or call "
    'show_widget(example="snake").'
)
WIDGET_RENDERED_EXAMPLE = "Rendered example '{name}' instead of your invalid spec."
WIDGET_STUB_ARGUMENTS = "<invalid widget spec omitted>"

# Bluetooth page (sections, rows, drawer)
GUI_BT_CONNECTED_GROUP = "Connected"
GUI_BT_FORGET_LABEL = "Forget"
GUI_BT_STOP_LABEL = "Stop"
GUI_BT_UNNAMED_ROW = "{count} unnamed devices"
GUI_BT_LINKED = "linked to Agentic"
GUI_BT_STATE_PAIRED = "paired"
GUI_BT_STATE_NEARBY = "nearby"
GUI_BT_SETTINGS_URL = "x-apple.systempreferences:com.apple.Bluetooth-Settings.extension"
GUI_BT_SETTINGS_NOTE = "Opened Bluetooth settings: macOS has no public API for this."
GUI_BT_DETAIL_SIGNAL = "Signal: {rssi} dBm"
GUI_BT_DETAIL_BATTERY = "Battery: {percent}%"
GUI_BT_DETAIL_KINDS = "Radio: {kinds}"
GUI_BT_SIGNAL_BARS = 4
GUI_BT_SIGNAL_BAR_WIDTH = 3
GUI_BT_SIGNAL_BAR_GAP = 2
GUI_BT_SIGNAL_BAR_STEP = 3
GUI_BT_SIGNAL_BAR_MIN = 4
GUI_BT_ROW_HEIGHT = 52
GUI_BT_ROW_ICON = 22
GUI_BT_CARD_RADIUS = 12
GUI_BT_DRAWER_MS = 200
GUI_BT_DOT = 8

# Printing card
GUI_PRINT_PERMISSION_LABEL = "Printing"
GUI_PRINT_PERMISSION_HINT = (
    "Ask every time shows a preview card first. Allow still shows it, "
    "with a 3 second countdown. Never turns the print tools off."
)
GUI_PRINT_TITLE = "Print request"
GUI_PRINT_PAGES = "{pages} page(s)"
GUI_PRINT_CANCEL = "Cancel"
GUI_PRINT_ALLOW = "Allow this time"
GUI_PRINT_COPIES = "Copies"
GUI_PRINT_PAPER = "Paper"
GUI_PRINT_PRINTER = "Printer"
GUI_PRINT_COUNTDOWN = "Printing in {seconds} s"
GUI_PRINT_CANCELLED = "Cancelled"
GUI_PRINT_EXPIRED = "No longer waiting for an answer."
GUI_PRINT_CANCEL_JOB = "Cancel job"
GUI_PRINT_SENT = "\u2713 Sent to {printer} \u00b7 {copies} {unit}, {paper}"
GUI_PRINT_FAILED = "\u2715 Print failed: {reason}"
GUI_PRINT_COPY = "copy"
GUI_PRINT_COPIES_PLURAL = "copies"
GUI_PRINT_REASON_MAX = 120
GUI_PRINT_TONE_OK = "ok"
GUI_PRINT_TONE_ERROR = "error"
GUI_PRINT_PRINTER_SAYS = "Printer says: {message}"
GUI_PRINT_NO_PREVIEW = "No preview"
GUI_PRINT_THUMB_PX = 160
GUI_PRINT_ZOOM_PX = 720
GUI_PRINT_TICK_MS = 1000
PRINT_SUBJECT_PREFIX = "print:"
MCP_NOT_EXPOSED = "The tool {tool} is not exposed by this server."
GUI_FILE_KIND_LABELS = {
    "document": "DOCX",
    "spreadsheet": "XLSX",
    "pdf": "PDF",
}
GUI_FILE_OPEN = "Open"
