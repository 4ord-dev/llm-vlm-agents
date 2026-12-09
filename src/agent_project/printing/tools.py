"""The print tools: list queues, prepare a preview, print after the owner agrees."""

from __future__ import annotations

import re
import subprocess
from pathlib import Path
from typing import Any

from docx.opc.exceptions import PackageNotFoundError

from agent_project.confirm import ConfirmationGate, run_gated
from agent_project.consts import (
    PRINT_SUBJECT_PREFIX,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_NOT_FOUND,
    STATUS_OK,
    TOOL_LIST_PRINTERS,
    TOOL_PREPARE_PRINT,
    TOOL_PRINT_DOCUMENT,
)
from agent_project.documents.constants import DOCX_SUFFIX
from agent_project.documents.docx_io import blocks_to_markdown, read_blocks
from agent_project.documents.tabular import TableError, read_table
from agent_project.mounts import Store, StorePathError
from agent_project.policy import PolicyState
from agent_project.printing.constants import (
    ATTACHMENT_EXAMPLE,
    BAD_INPUT,
    COMMAND_TIMEOUT_S,
    IMAGE_SUFFIXES,
    JOB_PATTERN,
    LEVEL_NEVER,
    LP,
    LPSTAT,
    MARKDOWN_SUFFIXES,
    NO_PRINTERS,
    NO_SOURCE,
    NOT_AVAILABLE,
    NOT_PRINTABLE_TYPE,
    NOT_PRINTED,
    OFF_MESSAGE,
    PDF_SOURCE_SUFFIX,
    PDF_SUFFIX,
    PREPARED,
    PREVIEW_SUFFIX,
    PRINT_FAILED,
    PRINT_SENT,
    PRINT_SENT_NO_ID,
    SECOND_PRINTER_REFUSED,
    TABLE_SUFFIXES,
    TEXT_SUFFIXES,
    TOO_MANY_INPUTS,
    UNKNOWN_PRINT_ID,
    UNKNOWN_PRINTER,
    USED_ATTACHMENT,
)
from agent_project.printing.printers import (
    Printer,
    command_env,
    list_printers,
    lp_available,
)
from agent_project.printing.render import (
    Rendered,
    RenderError,
    render_image,
    render_pdf,
    render_table,
    render_text,
)
from agent_project.printing.spool import PrintJob
from agent_project.printing.tool_args import (
    ListPrintersArgs,
    PreparePrintArgs,
    PrintDocumentArgs,
)
from agent_project.results import ToolObservation, observation
from agent_project.tool_input import lenient_tool

_ARGS = {
    TOOL_LIST_PRINTERS: ListPrintersArgs,
    TOOL_PREPARE_PRINT: PreparePrintArgs,
    TOOL_PRINT_DOCUMENT: PrintDocumentArgs,
}
PRINT_TOOL_NAMES = frozenset(_ARGS)
_DESCRIPTIONS = {
    TOOL_LIST_PRINTERS: "List printers: queue name, display name, default, state.",
    TOOL_PREPARE_PRINT: (
        "Render an image, PDF, DOCX, text, markdown, CSV/XLSX range or inline "
        "text/table to a PDF with a preview card. It prints nothing."
    ),
    TOOL_PRINT_DOCUMENT: (
        "Send a prepared document to its printer. Python asks the owner first."
    ),
}


def print_specs() -> list[dict[str, Any]]:
    """Tool specs shown to the model while printing is available."""
    return [
        lenient_tool(model, name, _DESCRIPTIONS[name]) for name, model in _ARGS.items()
    ]


def _choose_printer(wanted: str | None, printers: list[Printer]) -> Printer | None:
    if wanted is None:
        return printers[0] if printers else None
    return next((item for item in printers if item.name == wanted), None)


def _bare_attachment(source: str, attachments: tuple[str, ...]) -> str:
    """`b1a78256db7b.png` -> the attached `/data/attachments/b1a78256db7b.png`."""
    if source.startswith("/"):
        return source
    return next(
        (path for path in attachments if path.rsplit("/", 1)[-1] == source), source
    )


def _pick_input(
    args: PreparePrintArgs, checks: PolicyState
) -> tuple[PreparePrintArgs, str | None] | ToolObservation:
    """Exactly one of source/text/table, or the turn's single attachment."""
    given = [
        name for name in ("source", "text", "table") if getattr(args, name) is not None
    ]
    if len(given) > 1:
        return observation(
            STATUS_INVALID,
            TOO_MANY_INPUTS.format(given=", ".join(given), example=ATTACHMENT_EXAMPLE),
        )
    if given == ["source"]:
        source = _bare_attachment(args.source, checks.attachments)
        return args.model_copy(update={"source": source}), None
    if given:
        return args, None
    if len(checks.attachments) != 1:
        return observation(STATUS_INVALID, NO_SOURCE)
    path = checks.attachments[0]
    return args.model_copy(update={"source": path}), path


def _render(args: PreparePrintArgs, store: Store, pdf: Path, preview: Path) -> Rendered:
    if args.table is not None:
        return render_table(args.table, pdf, preview, args.paper, args.orientation)
    if args.text is not None:
        return render_text(
            args.text, pdf, preview, args.paper, args.orientation, markdown=False
        )
    if args.source is None:
        raise RenderError(NO_SOURCE)
    try:
        _normalized, host = store.resolve(args.source)
    except StorePathError as error:
        raise RenderError(str(error)) from error
    suffix = host.suffix.lower()
    if suffix in IMAGE_SUFFIXES:
        return render_image(host, pdf, preview, args.paper, args.orientation, args.fit)
    if suffix == PDF_SOURCE_SUFFIX:
        return render_pdf(host, pdf, preview)
    if suffix == DOCX_SUFFIX:
        text = blocks_to_markdown(read_blocks(host))
        return render_text(
            text, pdf, preview, args.paper, args.orientation, markdown=True
        )
    if suffix in MARKDOWN_SUFFIXES or suffix in TEXT_SUFFIXES:
        text = host.read_text(encoding="utf-8", errors="replace")
        return render_text(
            text,
            pdf,
            preview,
            args.paper,
            args.orientation,
            markdown=suffix in MARKDOWN_SUFFIXES,
        )
    if suffix in TABLE_SUFFIXES:
        rows = read_table(host, args.sheet, args.cell_range)
        return render_table(rows, pdf, preview, args.paper, args.orientation)
    raise RenderError(NOT_PRINTABLE_TYPE)


def _prepare(
    args: PreparePrintArgs, store: Store, checks: PolicyState
) -> ToolObservation:
    picked = _pick_input(args, checks)
    if isinstance(picked, ToolObservation):
        return picked
    args, attached = picked
    printers = list_printers()
    if not printers:
        message = NO_PRINTERS if lp_available() else NOT_AVAILABLE
        return observation(STATUS_NOT_FOUND, message)
    printer = _choose_printer(args.printer, printers)
    if printer is None:
        return observation(
            STATUS_NOT_FOUND, UNKNOWN_PRINTER.format(printer=args.printer)
        )
    spool = checks.printing.spool
    source_key = args.source or args.title
    if source_key in checks.failed_print_sources:
        return observation(STATUS_DENIED, SECOND_PRINTER_REFUSED)
    earlier = spool.get(checks.prepared_prints.get((source_key, printer.name), ""))
    if earlier is not None and not earlier.sent:
        return observation(
            STATUS_OK,
            PREPARED.format(
                pages=earlier.pages, paper=earlier.paper, printer=printer.display_name
            ),
            print_id=earlier.print_id,
            pages=earlier.pages,
            paper=earlier.paper,
            printer=printer.name,
            copies=earlier.copies,
        )
    print_id = spool.new_id()
    pdf = spool.root / f"{print_id}{PDF_SUFFIX}"
    preview = spool.root / f"{print_id}{PREVIEW_SUFFIX}"
    try:
        rendered = _render(args, store, pdf, preview)
    except (RenderError, TableError, PackageNotFoundError, OSError) as error:
        field = next(
            name for name in ("table", "text", "source") if getattr(args, name)
        )
        label = f"{field} ({args.source})" if field == "source" else field
        return observation(STATUS_INVALID, BAD_INPUT.format(field=label, reason=error))
    spool.add(
        PrintJob(
            print_id=print_id,
            title=args.title,
            pdf_path=rendered.pdf_path,
            preview_path=rendered.preview_path,
            pages=rendered.pages,
            paper=args.paper,
            printer=printer.name,
            copies=args.copies,
            source=source_key,
        )
    )
    checks.prepared_prints[(source_key, printer.name)] = print_id
    message = PREPARED.format(
        pages=rendered.pages, paper=args.paper, printer=printer.display_name
    )
    if attached is not None:
        message = f"{message} {USED_ATTACHMENT.format(path=attached)}"
    return observation(
        STATUS_OK,
        message,
        print_id=print_id,
        pages=rendered.pages,
        paper=args.paper,
        printer=printer.name,
        copies=args.copies,
    )


def _job_id_in(text: str) -> str:
    """The first CUPS job id (`queue-12`) in output of any language, or ''."""
    match = re.search(JOB_PATTERN, text)
    return match.group(0) if match else ""


def _newest_job(queue: str) -> str:
    """The newest job of a queue from `lpstat -o`, whatever the language."""
    try:
        done = subprocess.run(
            [LPSTAT, "-o", queue],
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_S,
            env=command_env(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired):
        return ""
    ids = [_job_id_in(line) for line in done.stdout.splitlines()]
    return next((item for item in reversed(ids) if item.startswith(queue)), "")


def _send(job: PrintJob, checks: PolicyState | None = None) -> ToolObservation:
    argv = [
        LP,
        "-d",
        job.printer,
        "-n",
        str(job.copies),
        "-o",
        f"media={job.paper}",
        "-o",
        "fit-to-page",
        str(job.pdf_path),
    ]
    try:
        done = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_S,
            env=command_env(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return _failed(job, checks, str(error))
    if done.returncode != 0:
        reason = (done.stderr or done.stdout).strip() or str(done.returncode)
        return _failed(job, checks, reason)
    job_id = _job_id_in(done.stdout) or _newest_job(job.printer)
    job.sent = True
    job.result = (
        PRINT_SENT.format(printer=job.printer, job_id=job_id)
        if job_id
        else PRINT_SENT_NO_ID.format(printer=job.printer)
    )
    return observation(STATUS_OK, job.result, job_id=job_id, printer=job.printer)


def _failed(job: PrintJob, checks: PolicyState | None, reason: str) -> ToolObservation:
    if checks is not None:
        checks.failed_print_sources.add(job.source)
    message = f"{PRINT_FAILED.format(reason=reason)} {NOT_PRINTED}"
    return observation(STATUS_INVALID, message)


def _print_document(
    args: PrintDocumentArgs, gate: ConfirmationGate, checks: PolicyState
) -> ToolObservation:
    job = checks.printing.spool.get(args.print_id)
    if job is None:
        return observation(
            STATUS_NOT_FOUND, UNKNOWN_PRINT_ID.format(print_id=args.print_id)
        )
    blocked = checks.sensitive_block()
    if blocked is not None:
        return blocked
    return run_gated(
        TOOL_PRINT_DOCUMENT,
        f"{PRINT_SUBJECT_PREFIX}{job.print_id}",
        gate,
        lambda: _send(job, checks),
    )


def run_print_tool(
    name: str,
    arguments: str | dict[str, Any],
    store: Store,
    gate: ConfirmationGate,
    checks: PolicyState,
) -> ToolObservation:
    """Run one print tool; the owner's setting decides before anything else."""
    context = checks.printing
    if context is None or (context.level == LEVEL_NEVER and name != TOOL_LIST_PRINTERS):
        return observation(STATUS_DENIED, OFF_MESSAGE)
    model = _ARGS[name]
    args = (
        model.model_validate(arguments)
        if isinstance(arguments, dict)
        else model.model_validate_json(arguments or "{}")
    )
    if name == TOOL_LIST_PRINTERS:
        printers = list_printers()
        message = (
            "Printers."
            if printers
            else (NO_PRINTERS if lp_available() else NOT_AVAILABLE)
        )
        return observation(
            STATUS_OK, message, printers=[item.public() for item in printers]
        )
    if name == TOOL_PREPARE_PRINT:
        return _prepare(args, store, checks)
    return _print_document(args, gate, checks)
