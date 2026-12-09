"""Names, limits and user-facing text of the printing package."""

LEVEL_ASK = "ask"
LEVEL_ALLOW = "allow"
LEVEL_NEVER = "never"
LEVELS = (LEVEL_ASK, LEVEL_ALLOW, LEVEL_NEVER)
LEVEL_DEFAULT = LEVEL_ASK
LEVEL_LABELS = {
    LEVEL_ALLOW: "Allow printing",
    LEVEL_ASK: "Ask every time",
    LEVEL_NEVER: "Never",
}

PAPER_A4 = "A4"
PAPER_A3 = "A3"
PAPER_LETTER = "Letter"
PAPERS = (PAPER_A4, PAPER_A3, PAPER_LETTER)
ORIENTATIONS = ("auto", "portrait", "landscape")
COLORS = ("auto", "color", "mono")
FITS = ("fit", "actual")
COPIES_MIN = 1
COPIES_MAX = 99

LPSTAT = "lpstat"
LP = "lp"
# Harmless on Linux. macOS CUPS tools ignore it and answer in the system language,
# so no output is ever parsed by its words.
LOCALE_ENV = {"LC_ALL": "C", "LANG": "C"}
COMMAND_TIMEOUT_S = 15.0
JOB_PATTERN = r"[\w.\-]+-\d+"
STATE_IDLE = "idle"
STATE_PRINTING = "printing"
STATE_DISABLED = "disabled"
STATE_UNKNOWN = "unknown"
ALLOW_COUNTDOWN_S = 3

PAGE_MARGIN_MM = 15.0
RENDER_DPI = 300
PREVIEW_WIDTH_PX = 480
PREVIEW_DPI = 72
MM_PER_INCH = 25.4
SPOOL_DIR_NAME = "spool"
PREVIEW_SUFFIX = ".png"
PDF_SUFFIX = ".pdf"
PRINT_ID_PREFIX = "pr-"
PRINT_ID_BYTES = 4
TEXT_FONT = "Menlo"
TABLE_FONT_PT = 9
BODY_FONT_PT = 11
IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".tif", ".tiff")
TEXT_SUFFIXES = (".txt", ".log", ".json", ".yaml", ".yml")
MARKDOWN_SUFFIXES = (".md", ".markdown")
TABLE_SUFFIXES = (".csv", ".xlsx", ".xlsm")
PDF_SOURCE_SUFFIX = ".pdf"
PDF_PAGE_PATTERN = rb"/Type\s*/Page(?!s)"

OFF_MESSAGE = "Printing is turned off in Settings."
NOT_AVAILABLE = "Printing is not available on this platform: no `lp` command."
NO_PRINTERS = "No printers are set up on this computer."
UNKNOWN_PRINT_ID = "No such print job: {print_id}. Call prepare_print first."
UNKNOWN_PRINTER = "No such printer: {printer}. Call list_printers first."
NO_SOURCE = (
    "Nothing to print. Give exactly one of source, text or table, "
    "for example source=/data/attachments/<name>.png."
)
TOO_MANY_INPUTS = (
    "Give exactly one of source, text or table (you sent {given}). "
    "For an attached file, send only source={example}."
)
ATTACHMENT_EXAMPLE = "/data/attachments/<name>.png"
BAD_INPUT = "Cannot prepare the print. {field}: {reason}"
USED_ATTACHMENT = "Used the attached file {path}."
PRINT_FAILED = "The print command failed: {reason}"
PRINT_SENT = "Sent to {printer} \u00b7 job {job_id}"
PRINT_SENT_NO_ID = "Sent to {printer}"
NOT_PRINTED = (
    "Not printed. Do not try another printer unless the owner asks. "
    "Tell the owner the reason."
)
SECOND_PRINTER_REFUSED = (
    "The first print of this file failed. Do not try another printer unless "
    "the owner asks. Tell the owner the reason."
)
PREPARED = "Prepared {pages} page(s) on {paper} for {printer}. Nothing is printed yet."
NOT_PRINTABLE_TYPE = "not a printable file type"
NOTE_PREVIEW_MISSING = "no preview for this file type"
