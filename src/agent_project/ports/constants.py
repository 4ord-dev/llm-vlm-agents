"""Names, limits and user-facing text of the ports package."""

COMMAND_TIMEOUT_S = 8.0
CACHE_TTL_S = 10.0
REFRESH_INTERVAL_MS = 5000

SP_USB_HOST = "SPUSBHostDataType"
SP_USB = "SPUSBDataType"
SP_THUNDERBOLT = "SPThunderboltDataType"
SP_DISPLAYS = "SPDisplaysDataType"
KEY_VOLUMES = "volumes"

ID_USB = "usb-"
ID_DISPLAY = "disp-"
ID_VOLUME = "vol-"
BSD_PATTERN = r"^disk\d+(s\d+)*$"

CONNECTOR_USB_C = "USB-C / Thunderbolt"
CONNECTOR_UNKNOWN = "unknown"
BUS_USB_C_MARKERS = ("USB 4", "THUNDERBOLT")
SPEEDS = {
    "low_speed": "USB 1 (1.5 Mb/s)",
    "full_speed": "USB 1 (12 Mb/s)",
    "high_speed": "USB 2 (480 Mb/s)",
    "super_speed": "USB 3 (5 Gb/s)",
    "super_speed_plus": "USB 3 (10 Gb/s)",
}
DISPLAY_PREFIX = "spdisplays_"
YES = "spdisplays_yes"
MIRROR_ON = "spdisplays_on"

# Tools
TOOL_LIST_PORT_DEVICES = "list_port_devices"
TOOL_DESCRIBE_PORT_DEVICE = "describe_port_device"
TOOL_LIST_DISPLAYS = "list_displays"
TOOL_EJECT_VOLUME = "eject_volume"
TOOL_OPEN_DISPLAY_SETTINGS = "open_display_settings"
ACTION_EJECT = "port_eject"
ACTION_OPEN_DISPLAYS = "port_open_displays"
PORT_TOOL_ACTIONS = {
    TOOL_EJECT_VOLUME: ACTION_EJECT,
    TOOL_OPEN_DISPLAY_SETTINGS: ACTION_OPEN_DISPLAYS,
}

PORTS_OFF_MESSAGE = "Port tools are switched off in Settings."
NOT_AVAILABLE = "Not available on this system."
UNKNOWN_ID = "No such item: {item}. Call list_port_devices first."
NOT_EXTERNAL = "Only external volumes listed by list_port_devices can be ejected."
EJECT_FAILED = "The volume could not be ejected: {reason}"
EJECTED = "Ejected {name}."
SETTINGS_OPENED = "Opened System Settings > Displays."
NOTE_PYUSB = "USB list needs the ports extra: uv sync --extra ports"
NOTE_PSUTIL = "Volume list needs the ports extra: uv sync --extra ports"
NOTE_SCREENINFO = "Display list needs the ports extra: uv sync --extra ports"
NOTE_COMMAND_FAILED = "{what} could not be read on this system."
DISPLAY_SETTINGS_URL = "x-apple.systempreferences:com.apple.Displays-Settings.extension"
