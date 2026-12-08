"""Names, limits and user-facing text of the bluetooth package."""

SCAN_MAX_S = 10
SCAN_DEFAULT_S = 5
HINT_AFTER_S = 5.0
RSSI_FLOOR = -100
RSSI_CEILING = -40
CALL_TIMEOUT_S = 12.0
MAX_WRITE_BYTES = 20
REGISTRY_FILE_NAME = "bluetooth.json"
ID_PREFIX = "bt-"
ID_HASH_CHARS = 6
BASE_UUID_SUFFIX = "-0000-1000-8000-00805f9b34fb"
SHORT_UUID_CHARS = 4

AUTH_ALLOWED = "allowed"
AUTH_DENIED = "denied"
AUTH_UNKNOWN = "unknown"
CB_AUTH_ALLOWED_ALWAYS = 3
CB_AUTH_DENIED = 2
CB_AUTH_RESTRICTED = 1

KIND_CLASSIC = "classic"
KIND_LE = "le"
LE_NAME_PREFIXES = ("LE_", "LE-")
CLASSIC_CACHE_S = 3.0

PROP_READ = "read"
PROP_WRITE = "write"
PROP_NOTIFY = "notify"

# The simulated peripherals
MOCK_HEART_ADDRESS = "MOCK-HEART-RATE"
MOCK_LED_ADDRESS = "MOCK-LED-LAMP"
MOCK_HEART_NAME = "Heart strap-sim"
MOCK_LED_NAME = "LED lamp-sim"
UUID_HEART_SERVICE = "0000180d" + BASE_UUID_SUFFIX
UUID_HEART_MEASUREMENT = "00002a37" + BASE_UUID_SUFFIX
UUID_LED_SERVICE = "0000ff00" + BASE_UUID_SUFFIX
UUID_LED_STATE = "0000ff01" + BASE_UUID_SUFFIX
MOCK_HEART_RATE_BPM = 72
MOCK_HEART_FLAGS = 0
MOCK_RSSI_HEART = -58
MOCK_RSSI_LED = -71
CHARACTERISTIC_NAMES = {
    UUID_HEART_SERVICE: "Heart Rate",
    UUID_HEART_MEASUREMENT: "Heart Rate Measurement",
    UUID_LED_SERVICE: "LED",
    UUID_LED_STATE: "LED state",
}

# Tools
TOOL_BT_SCAN = "bt_scan"
TOOL_BT_LIST_KNOWN = "bt_list_known"
TOOL_BT_CONNECT = "bt_connect"
TOOL_BT_READ = "bt_read"
TOOL_BT_WRITE = "bt_write"
TOOL_BT_DISCONNECT = "bt_disconnect"
TOOL_BT_FORGET = "bt_forget"
ACTION_BT_CONNECT = "bt_connect"
ACTION_BT_WRITE = "bt_write"
ACTION_BT_DISCONNECT = "bt_disconnect"
ACTION_BT_FORGET = "bt_forget"
BT_TOOL_ACTIONS = {
    TOOL_BT_CONNECT: ACTION_BT_CONNECT,
    TOOL_BT_WRITE: ACTION_BT_WRITE,
    TOOL_BT_DISCONNECT: ACTION_BT_DISCONNECT,
    TOOL_BT_FORGET: ACTION_BT_FORGET,
}

BLUETOOTH_OFF_MESSAGE = "Bluetooth tools are switched off in Settings."
UNKNOWN_ID = "No Bluetooth device with id {item}. Call bt_scan first."
UNKNOWN_CHARACTERISTIC = "The device has no characteristic {uuid}."
NOT_WRITABLE = "That characteristic cannot be written."
NOT_CONNECTED = "{name} is not connected. Call bt_connect first."
BAD_VALUE = "value must be 1 to {limit} bytes of hex, for example 01 or 0aff."
BAD_UUID = "characteristic must be a UUID or a 4-digit short UUID."
NOT_INSTALLED = "Bluetooth support is not installed: uv sync --extra bluetooth"
FAILED = "Bluetooth failed: {reason}"
PERMISSION_HINT = (
    "No devices found. If you run the app from Terminal, allow Terminal in "
    "System Settings > Privacy & Security > Bluetooth, then scan again."
)
PAIR_NOTE = (
    "macOS pairs by itself the first time an encrypted characteristic is "
    "accessed; Connect just opens the connection."
)
CLASSIC_NOTE = (
    "Classic devices (headphones, mice) are listed only; they cannot be "
    "controlled here."
)
