"""The document tools: create, read and edit .docx and .xlsx, export to PDF."""

from __future__ import annotations

import tempfile
from pathlib import Path
from typing import Any

from docx.opc.exceptions import PackageNotFoundError
from openpyxl.utils.exceptions import InvalidFileException

from agent_project.confirm import ConfirmationGate, run_gated
from agent_project.consts import (
    STATUS_ALREADY_EXISTS,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TOOL_ADD_SHEET,
    TOOL_CREATE_DOCUMENT,
    TOOL_CREATE_SPREADSHEET,
    TOOL_EDIT_DOCUMENT,
    TOOL_EXPORT_PDF,
    TOOL_READ_DOCUMENT,
    TOOL_READ_SHEET,
    TOOL_WRITE_CELLS,
)
from agent_project.documents.constants import (
    CELLS_WRITTEN,
    CREATED_DOCUMENT,
    CREATED_SHEETS,
    CSV_SUFFIX,
    DOCX_SUFFIX,
    EDITED,
    EXISTS,
    EXPORT_SOURCE,
    EXPORTED,
    MAX_BLOCKS,
    MAX_WRITE_CELLS,
    MISSING,
    PDF_SUFFIX,
    SHEET_ADDED,
    SHEET_READ_SUFFIXES,
    TOO_MANY_BLOCKS,
    TOO_MANY_CELLS,
    UNREADABLE,
    WRONG_TYPE,
    XLSX_SUFFIX,
    XLSX_SUFFIXES,
)
from agent_project.documents.docx_io import (
    DocumentError,
    blocks_to_markdown,
    create_docx,
    edit_docx,
    read_blocks,
)
from agent_project.documents.tabular import TableError, read_csv_rows
from agent_project.documents.tool_args import (
    AddSheetArgs,
    CreateDocumentArgs,
    CreateSpreadsheetArgs,
    EditDocumentArgs,
    ExportPdfArgs,
    ReadDocumentArgs,
    ReadSheetArgs,
    WriteCellsArgs,
)
from agent_project.documents.xlsx_io import (
    SheetError,
    add_sheet,
    create_xlsx,
    read_cells,
    write_cells,
)
from agent_project.files.save import emit_file_changed
from agent_project.files.tree import notify_parents
from agent_project.mounts import Store, StorePathError
from agent_project.policy import PolicyState
from agent_project.printing.render import (
    RenderError,
    render_table,
    render_text,
)
from agent_project.results import ToolObservation, observation
from agent_project.tool_input import lenient_tool

_ARGS = {
    TOOL_CREATE_DOCUMENT: CreateDocumentArgs,
    TOOL_READ_DOCUMENT: ReadDocumentArgs,
    TOOL_EDIT_DOCUMENT: EditDocumentArgs,
    TOOL_CREATE_SPREADSHEET: CreateSpreadsheetArgs,
    TOOL_READ_SHEET: ReadSheetArgs,
    TOOL_WRITE_CELLS: WriteCellsArgs,
    TOOL_ADD_SHEET: AddSheetArgs,
    TOOL_EXPORT_PDF: ExportPdfArgs,
}
DOCUMENT_TOOL_NAMES = frozenset(_ARGS)
_DESCRIPTIONS = {
    TOOL_CREATE_DOCUMENT: (
        "Create a new .docx from blocks: heading, paragraph, bullets, numbered, "
        'table, page_break, image. Heading and paragraph carry "text", lists '
        'carry "items", a table carries "rows". Never replaces a file.'
    ),
    TOOL_READ_DOCUMENT: "Read a .docx as numbered blocks, one page at a time.",
    TOOL_EDIT_DOCUMENT: (
        "Change a .docx: append, replace_text, insert_after_heading, "
        "delete_paragraph. Python asks the owner first."
    ),
    TOOL_CREATE_SPREADSHEET: (
        "Create a new .xlsx. A cell starting with = is a formula. "
        "Never replaces a file."
    ),
    TOOL_READ_SHEET: "Read rows of a .xlsx or .csv file, one page at a time.",
    TOOL_WRITE_CELLS: (
        "Write rows into an .xlsx sheet from a start cell. Python asks the owner."
    ),
    TOOL_ADD_SHEET: "Add an empty sheet to an .xlsx. Python asks the owner first.",
    TOOL_EXPORT_PDF: "Write a PDF next to a .docx, .xlsx, .csv, .md or .txt file.",
}
_READ_ERRORS = (
    PackageNotFoundError,
    InvalidFileException,
    TableError,
    OSError,
    KeyError,
    ValueError,
)


def document_specs() -> list[dict[str, Any]]:
    """Tool specs for the model."""
    return [
        lenient_tool(model, name, _DESCRIPTIONS[name]) for name, model in _ARGS.items()
    ]


def _resolve(store: Store, path: str) -> tuple[str, Path]:
    return store.resolve(path)


def _image_host(store: Store):
    def host_of(path: str) -> Path | None:
        try:
            _virtual, host = store.resolve(path)
        except StorePathError:
            return None
        return host if host.is_file() else None

    return host_of


def _new_file(store: Store, path: str, suffixes: tuple[str, ...]):
    """The virtual and host path for a file to create, or an observation."""
    try:
        virtual, host = _resolve(store, path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if host.suffix.lower() not in suffixes:
        return observation(
            STATUS_INVALID, WRONG_TYPE.format(suffix=suffixes[0]), virtual_path=virtual
        )
    if host.exists():
        return observation(STATUS_ALREADY_EXISTS, EXISTS, virtual_path=virtual)
    return virtual, host


def _existing_file(store: Store, path: str, suffixes: tuple[str, ...]):
    """The virtual and host path of a file that must exist, or an observation."""
    try:
        virtual, host = _resolve(store, path)
    except StorePathError as error:
        return observation(STATUS_INVALID, str(error))
    if host.suffix.lower() not in suffixes:
        return observation(
            STATUS_INVALID, WRONG_TYPE.format(suffix=suffixes[0]), virtual_path=virtual
        )
    if not host.is_file():
        return observation(STATUS_NOT_FOUND, MISSING, virtual_path=virtual)
    return virtual, host


def _create_document(args: CreateDocumentArgs, store: Store) -> ToolObservation:
    target = _new_file(store, args.path, (DOCX_SUFFIX,))
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target
    if len(args.blocks) > MAX_BLOCKS:
        return observation(STATUS_INVALID, TOO_MANY_BLOCKS)
    try:
        create_docx(host, args.title, args.blocks, _image_host(store))
    except DocumentError as error:
        host.unlink(missing_ok=True)
        return observation(STATUS_INVALID, str(error), virtual_path=virtual)
    emit_file_changed(virtual)
    notify_parents(virtual)
    return observation(
        STATUS_OK,
        CREATED_DOCUMENT.format(blocks=len(args.blocks)),
        virtual_path=virtual,
        file_kind="document",
    )


def _page(items: list[Any], offset: int, limit: int) -> dict[str, Any]:
    window = items[offset : offset + limit]
    more = offset + limit < len(items)
    return {
        "total": len(items),
        "offset": offset,
        "next_offset": offset + limit if more else None,
        "items": window,
    }


def _read_document(args: ReadDocumentArgs, store: Store) -> ToolObservation:
    target = _existing_file(store, args.path, (DOCX_SUFFIX,))
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target
    try:
        blocks = read_blocks(host)
    except _READ_ERRORS as error:
        return observation(
            STATUS_INVALID, UNREADABLE.format(kind="a document", reason=error)
        )
    page = _page(blocks, args.offset, args.limit)
    return observation(
        STATUS_OK,
        "Document blocks.",
        virtual_path=virtual,
        blocks=page["items"],
        total=page["total"],
        next_offset=page["next_offset"],
        text=" ".join(b.get("text", "") for b in page["items"] if b.get("text")),
    )


def _create_spreadsheet(args: CreateSpreadsheetArgs, store: Store) -> ToolObservation:
    target = _new_file(store, args.path, (XLSX_SUFFIX,))
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target
    if sum(len(row) for sheet in args.sheets for row in sheet.rows) > MAX_WRITE_CELLS:
        return observation(STATUS_INVALID, TOO_MANY_CELLS)
    try:
        create_xlsx(host, args.sheets, args.header)
    except SheetError as error:
        host.unlink(missing_ok=True)
        return observation(STATUS_INVALID, str(error), virtual_path=virtual)
    return observation(
        STATUS_OK,
        CREATED_SHEETS.format(sheets=len(args.sheets)),
        virtual_path=virtual,
        file_kind="spreadsheet",
    )


def _read_sheet(args: ReadSheetArgs, store: Store) -> ToolObservation:
    target = _existing_file(store, args.path, SHEET_READ_SUFFIXES)
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target
    try:
        if host.suffix.lower() == CSV_SUFFIX:
            names, chosen, rows = [], "", read_csv_rows(host)
        else:
            names, chosen, rows = read_cells(host, args.sheet, args.cell_range)
    except (SheetError, *_READ_ERRORS) as error:
        return observation(
            STATUS_INVALID, UNREADABLE.format(kind="a table", reason=error)
        )
    page = _page(rows, args.offset, args.limit)
    return observation(
        STATUS_OK,
        "Rows.",
        virtual_path=virtual,
        sheets=names,
        sheet=chosen,
        rows=page["items"],
        total=page["total"],
        next_offset=page["next_offset"],
    )


def _gated(
    tool: str,
    virtual: str,
    gate: ConfirmationGate,
    checks: PolicyState,
    run,
) -> ToolObservation:
    blocked = checks.sensitive_block()
    if blocked is not None:
        return blocked
    return run_gated(tool, virtual, gate, run)


def _edit_document(
    args: EditDocumentArgs, store: Store, gate: ConfirmationGate, checks: PolicyState
) -> ToolObservation:
    target = _existing_file(store, args.path, (DOCX_SUFFIX,))
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target

    def run() -> ToolObservation:
        try:
            summary = edit_docx(host, args.ops, _image_host(store))
        except (DocumentError, *_READ_ERRORS) as error:
            return observation(STATUS_INVALID, str(error), virtual_path=virtual)
        return observation(
            STATUS_OK,
            EDITED.format(summary=summary),
            virtual_path=virtual,
            file_kind="document",
        )

    return _gated(TOOL_EDIT_DOCUMENT, virtual, gate, checks, run)


def _write_cells(
    args: WriteCellsArgs, store: Store, gate: ConfirmationGate, checks: PolicyState
) -> ToolObservation:
    target = _existing_file(store, args.path, XLSX_SUFFIXES)
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target
    if sum(len(row) for row in args.rows) > MAX_WRITE_CELLS:
        return observation(STATUS_INVALID, TOO_MANY_CELLS)

    def run() -> ToolObservation:
        try:
            cells = write_cells(host, args.sheet, args.start_cell, args.rows)
        except (SheetError, *_READ_ERRORS) as error:
            return observation(STATUS_INVALID, str(error), virtual_path=virtual)
        return observation(
            STATUS_OK,
            CELLS_WRITTEN.format(cells=cells, start=args.start_cell),
            virtual_path=virtual,
            file_kind="spreadsheet",
        )

    return _gated(TOOL_WRITE_CELLS, virtual, gate, checks, run)


def _add_sheet(
    args: AddSheetArgs, store: Store, gate: ConfirmationGate, checks: PolicyState
) -> ToolObservation:
    target = _existing_file(store, args.path, XLSX_SUFFIXES)
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target

    def run() -> ToolObservation:
        try:
            title = add_sheet(host, args.name)
        except (SheetError, *_READ_ERRORS) as error:
            return observation(STATUS_INVALID, str(error), virtual_path=virtual)
        return observation(
            STATUS_OK,
            SHEET_ADDED.format(sheet=title),
            virtual_path=virtual,
            file_kind="spreadsheet",
        )

    return _gated(TOOL_ADD_SHEET, virtual, gate, checks, run)


def _export_pdf(args: ExportPdfArgs, store: Store) -> ToolObservation:
    target = _existing_file(
        store, args.path, (DOCX_SUFFIX, *SHEET_READ_SUFFIXES, ".md", ".txt")
    )
    if isinstance(target, ToolObservation):
        return target
    virtual, host = target
    destination = host.with_suffix(PDF_SUFFIX)
    if destination.exists():
        return observation(
            STATUS_ALREADY_EXISTS, EXISTS, virtual_path=store.to_virtual(destination)
        )
    suffix = host.suffix.lower()
    try:
        with tempfile.TemporaryDirectory() as scratch:
            preview = Path(scratch) / "preview.png"
            if suffix == DOCX_SUFFIX:
                text = blocks_to_markdown(read_blocks(host))
                rendered = render_text(
                    text, destination, preview, args.paper, "auto", markdown=True
                )
            elif suffix in SHEET_READ_SUFFIXES:
                rows = (
                    read_csv_rows(host)
                    if suffix == CSV_SUFFIX
                    else read_cells(host, None, None)[2]
                )
                rendered = render_table(rows, destination, preview, args.paper, "auto")
            else:
                text = host.read_text(encoding="utf-8", errors="replace")
                rendered = render_text(
                    text,
                    destination,
                    preview,
                    args.paper,
                    "auto",
                    markdown=suffix == ".md",
                )
    except (RenderError, SheetError, *_READ_ERRORS) as error:
        destination.unlink(missing_ok=True)
        return observation(
            STATUS_INVALID, UNREADABLE.format(kind=EXPORT_SOURCE, reason=error)
        )
    return observation(
        STATUS_OK,
        EXPORTED.format(pages=rendered.pages),
        virtual_path=store.to_virtual(destination),
        pages=rendered.pages,
        file_kind="pdf",
    )


def run_document_tool(
    name: str,
    arguments: str | dict[str, Any],
    store: Store,
    gate: ConfirmationGate,
    checks: PolicyState,
) -> ToolObservation:
    """Run one document tool. Edits of existing files need an owner grant."""
    model = _ARGS[name]
    args = (
        model.model_validate(arguments)
        if isinstance(arguments, dict)
        else model.model_validate_json(arguments or "{}")
    )
    if name == TOOL_CREATE_DOCUMENT:
        return _create_document(args, store)
    if name == TOOL_READ_DOCUMENT:
        return _read_document(args, store)
    if name == TOOL_CREATE_SPREADSHEET:
        return _create_spreadsheet(args, store)
    if name == TOOL_READ_SHEET:
        return _read_sheet(args, store)
    if name == TOOL_EXPORT_PDF:
        return _export_pdf(args, store)
    if name == TOOL_EDIT_DOCUMENT:
        return _edit_document(args, store, gate, checks)
    if name == TOOL_WRITE_CELLS:
        return _write_cells(args, store, gate, checks)
    return _add_sheet(args, store, gate, checks)
