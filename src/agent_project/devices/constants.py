"""Names, limits and user-facing text of the devices package."""

SERVICE_TYPE = "_agentic._tcp.local."
PROTOCOL_VERSION = 1
ACCEPTED_VERSIONS = ("1", "2")
HKDF_INFO = b"agentic-pair-v1"
KEY_BYTES = 32
NONCE_BYTES = 16
DESK_ID_BYTES = 8
CODE_DIGITS = 6
REPLAY_WINDOW_S = 60.0
PAIR_MAX_ATTEMPTS = 5
MAX_FRAME_BYTES = 65_536
REQUEST_TIMEOUT_S = 8.0
PING_TOOLS_MS = 15000
TOOLS_HASH_KEY = "tools_hash"
TOOLS_UPDATED = "updated"
TOOLS_SAME = "same"
TOOLS_ABSENT = "absent"
DISCOVER_MAX_S = 8
DISCOVER_DEFAULT_S = 4
HUB_CALL_MARGIN_S = 4.0
VIRTUAL_ID_PREFIX = "dev-"
REGISTRY_FILE_NAME = "devices.json"
SECRET_PREFIX = "device-"
DESK_ID_SECRET = "desk-id"
KIND_COMPANION = "companion"
TRANSPORT_LAN = "lan"
ADDRESS_MASK = "{a}.{b}.x.x"
MANUAL_KEY_PREFIX = "manual:"
ADDRESS_PATTERN = r"^[A-Za-z0-9.\-]{1,253}:[0-9]{1,5}$"
MAX_PORT = 65_535
BAD_ADDRESS = "Enter the address as host:port, for example 192.168.1.20:7788."
ACTIVITY_MAX = 200
MOCK_CODE = "123456"
MOCK_KEY_BYTES = 16

# Permission levels (settings.device_permission)
LEVEL_OFF = "off"
LEVEL_ASK = "ask"
LEVEL_TRUSTED = "trusted"
LEVEL_FULL = "full"
LEVELS = (LEVEL_OFF, LEVEL_ASK, LEVEL_TRUSTED, LEVEL_FULL)
LEVEL_DEFAULT = LEVEL_ASK
LEVEL_LABELS = {
    LEVEL_OFF: "Off",
    LEVEL_ASK: "Ask every time",
    LEVEL_TRUSTED: "Allow trusted devices",
    LEVEL_FULL: "Full access",
}

# Action classes the policy decides on
CLASS_READ = "read"
CLASS_NOTIFY = "notify"
CLASS_ACT = "act"
CLASS_DISCONNECT = "disconnect"
CLASS_PAIR = "pair"
CLASS_FORGET = "forget"

VERDICT_ALLOW = "allow"
VERDICT_ASK = "ask"
VERDICT_DENY = "deny"

# Companion commands
CMD_PING = "ping"
CMD_INFO = "info"
CMD_NOTIFY = "notify"
CMD_SHOW_TEXT = "show_text"
CMD_CLIPBOARD_GET = "clipboard_get"
CMD_CLIPBOARD_SET = "clipboard_set"
CMD_LIST_SKILLS = "list_skills"
CMD_RUN_SKILL = "run_skill"
CMD_LIST_TOOLS = "list_tools"
CMD_LIST_PATHS = "list_paths"
CMD_LIST_DIR = "list_dir"
CMD_READ_FILE = "read_file"
CMD_WRITE_FILE = "write_file"
CMD_MKDIR = "mkdir"
CMD_MOVE = "move"
CMD_COPY = "copy"
CMD_DELETE = "delete"
CMD_CALL_TOOL = "call_tool"
CMD_LIST_PORTS = "list_ports"
CMD_DESCRIBE_PORT = "describe_port"
CMD_PORT_CALL = "port_call"
CMD_PORT_MAN = "port_man"
CMD_UPDATE = "update_companion"
UPDATE_CHUNK_BYTES = 24 * 1024
UPDATE_ACTION = "update_companion"
PORT_OP_LIST = "list"
PORT_OP_DESCRIBE = "describe"
PORT_OP_CALL = "call"
PORT_OP_MAN = "man"
DOC_MAX = 80
MAN_MAX = 400
HINT_MAX = 300
DATE_HINT = "YYYY-MM-DDTHH:MM:SS"
DESCRIBE_FIRST = "describe first"
NO_MANUAL = "no manual"
PORT_READ_PREFIX = "get_"
STATUS_BAD_ARGS = "bad_args"
STATUS_ALREADY_DONE = "already_done"
STATUS_MAN_UNAVAILABLE = "man_unavailable"
MAN_UNAVAILABLE = "man_unavailable: port_man is not in [tools].allow on {name}"
WRITE_FILE_MAX = 32 * 1024
IMAGE_MAX_MIB = 25
_BYTES_PER_MIB = 1024 * 1024
IMAGE_MAX_BYTES = IMAGE_MAX_MIB * _BYTES_PER_MIB
READ_ENCODING_BASE64 = "base64"
COMMAND_CLASSES = {
    CMD_PING: CLASS_READ,
    CMD_INFO: CLASS_READ,
    CMD_LIST_SKILLS: CLASS_READ,
    CMD_LIST_TOOLS: CLASS_READ,
    CMD_LIST_PATHS: CLASS_READ,
    CMD_LIST_DIR: CLASS_READ,
    CMD_READ_FILE: CLASS_READ,
    CMD_WRITE_FILE: CLASS_ACT,
    CMD_MKDIR: CLASS_ACT,
    CMD_MOVE: CLASS_ACT,
    CMD_COPY: CLASS_ACT,
    CMD_DELETE: CLASS_ACT,
    CMD_NOTIFY: CLASS_NOTIFY,
    CMD_SHOW_TEXT: CLASS_NOTIFY,
    CMD_CLIPBOARD_GET: CLASS_ACT,
    CMD_CLIPBOARD_SET: CLASS_ACT,
    CMD_RUN_SKILL: CLASS_ACT,
    CMD_CALL_TOOL: CLASS_ACT,
    CMD_LIST_PORTS: CLASS_READ,
    CMD_DESCRIBE_PORT: CLASS_ACT,
    CMD_PORT_CALL: CLASS_ACT,
    CMD_PORT_MAN: CLASS_READ,
}

# Message types
MSG_HELLO = "hello"
MSG_PAIR = "pair"
MSG_PAIRED = "paired"
MSG_COMMAND = "command"
MSG_RESULT = "result"
MSG_ERROR = "error"

# Agent tools
TOOL_LIST_DEVICES = "list_devices"
TOOL_DISCOVER_DEVICES = "discover_devices"
TOOL_PAIR_DEVICE = "pair_device"
TOOL_DEVICE_INFO = "device_info"
TOOL_SEND_TO_DEVICE = "send_to_device"
TOOL_CONNECT_DEVICE = "connect_device"
TOOL_DEVICE_TOOLS = "device_tools"
TOOL_DEVICE_FILES = "device_files"
TOOL_DEVICE_PORTS = "device_ports"
TOOL_DISCONNECT_DEVICE = "disconnect_device"
TOOL_FORGET_DEVICE = "forget_device"
ACTION_DEVICE_PAIR = "device_pair"
ACTION_DEVICE_SEND = "device_send"
ACTION_DEVICE_DISCONNECT = "device_disconnect"
ACTION_DEVICE_FORGET = "device_forget"
ACTION_DEVICE_PORTS = "device_ports"
DEVICE_TOOL_ACTIONS = {
    TOOL_PAIR_DEVICE: ACTION_DEVICE_PAIR,
    TOOL_SEND_TO_DEVICE: ACTION_DEVICE_SEND,
    TOOL_DISCONNECT_DEVICE: ACTION_DEVICE_DISCONNECT,
    TOOL_FORGET_DEVICE: ACTION_DEVICE_FORGET,
    TOOL_DEVICE_PORTS: ACTION_DEVICE_PORTS,
}
PAIR_CODE_PATTERN = r"^\d{6}$"
PREVIEW_CHARS = 60
MAX_ARGS_JSON_CHARS = 2000
DEVICES_OFF_MESSAGE = "Device tools are switched off in Settings."
DENIED_BY_LEVEL = "The owner's device permission is {level}: {tool} is not allowed."
BAD_ARGS_JSON = "args_json must be a JSON object of text values."
TAINT_NOTE = "device text carried an injected instruction"
