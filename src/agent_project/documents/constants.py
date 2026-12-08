"""Names, limits and user-facing text of the document tools."""

DOCX_SUFFIX = ".docx"
XLSX_SUFFIXES = (".xlsx", ".xlsm")
XLSX_SUFFIX = ".xlsx"
CSV_SUFFIX = ".csv"
PDF_SUFFIX = ".pdf"
SHEET_READ_SUFFIXES = (CSV_SUFFIX, *XLSX_SUFFIXES)

MAX_BLOCKS = 500
MAX_WRITE_CELLS = 10000
READ_PAGE_BLOCKS = 50
READ_PAGE_ROWS = 100
IMAGE_WIDTH_IN = 6.0
SHEET_TITLE_MAX = 31
TITLE_HEADING_LEVEL = 0
TABLE_STYLE = "Table Grid"
BULLET_STYLE = "List Bullet"
NUMBER_STYLE = "List Number"
HEADING_STYLE_PREFIX = "Heading "
PAGE_BREAK_ATTR = "w:br"
PAGE_BREAK_TYPE = "page"
DRAWING_TAG = "w:drawing"
FORMULA_PREFIX = "="
NUMBER_PATTERN = r"^-?(0|[1-9]\d*)(\.\d+)?$"
MARKDOWN_HEADING = "#"
NO_LIMIT = 10**9

BLOCK_HEADING = "heading"
BLOCK_PARAGRAPH = "paragraph"
BLOCK_BULLETS = "bullets"
BLOCK_NUMBERED = "numbered"
BLOCK_BULLET_ITEM = "bullet"
BLOCK_NUMBER_ITEM = "numbered_item"
BLOCK_TABLE = "table"
BLOCK_PAGE_BREAK = "page_break"
BLOCK_IMAGE = "image"

OP_APPEND = "append"
OP_REPLACE = "replace_text"
OP_INSERT_AFTER = "insert_after_heading"
OP_DELETE = "delete_paragraph"

WRONG_TYPE = "Use a {suffix} file."
EXISTS = "That file already exists. Edit it, or pick a new name."
MISSING = "That file is not in the store."
BAD_BLOCK = "Block {index} ({kind}) needs {need}."
TOO_MANY_BLOCKS = f"At most {MAX_BLOCKS} blocks per call."
TOO_MANY_CELLS = f"At most {MAX_WRITE_CELLS} cells per call."
BAD_IMAGE = "Image {path} is not a readable file in the store."
UNREADABLE = "That file could not be read as {kind}: {reason}"
NO_SUCH_SHEET = "No sheet named {sheet}: {sheets}"
SHEET_EXISTS = "A sheet named {sheet} already exists."
BAD_SHEET_NAME = "Sheet names are 1 to 31 characters without []:*?/\\ ."
NO_HEADING = "No heading named {heading}."
NO_PARAGRAPH = "No block at index {index}."
NOTHING_FOUND = "The text was not found; nothing changed."
EXPORT_SOURCE = "Export a .docx, .xlsx, .csv, .md or .txt file."
EXPORTED = "PDF written: {pages} page(s)."
EDITED = "Document changed: {summary}."
CELLS_WRITTEN = "Wrote {cells} cell(s) from {start}."
SHEET_ADDED = "Sheet {sheet} added."
CREATED_DOCUMENT = "Document created: {blocks} block(s)."
CREATED_SHEETS = "Spreadsheet created: {sheets} sheet(s)."
NEEDS = "{op} needs {need}."
