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
    TOOL_CANCEL_PRINT_JOB,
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
    APPROVED_ON_CARD,
    ATTACHMENT_EXAMPLE,
    BAD_INPUT,
    CANCEL,
    CANCEL_FAILED,
    CANCEL_SUBJECT_PREFIX,
    COMMAND_TIMEOUT_S,
    IMAGE_SUFFIXES,
    JOB_CANCELLED,
    JOB_DONE_STATE,
    JOB_ENDED,
    JOB_ENDED_STATES,
    JOB_PATTERN,
    JOB_QUEUE_PROBLEM_STATES,
    LEVEL_NEVER,
    LP,
    LPSTAT,
    MARKDOWN_SUFFIXES,
    NO_PRINTERS,
    NO_SOURCE,
    NOT_AVAILABLE,
    NOT_OUR_JOB,
    NOT_PRINTABLE_TYPE,
    NOT_PRINTED,
    OFF_MESSAGE,
    OWNER_CHANGED,
    PDF_SOURCE_SUFFIX,
    PDF_SUFFIX,
    PREPARED,
    PREVIEW_SUFFIX,
    PRINT_DONE,
    PRINT_FAILED,
    PRINT_QUEUED,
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
from agent_project.printing.reasons import Problem, is_error_reason, problem_for
from agent_project.printing.render import (
    Rendered,
    RenderError,
    render_image,
    render_pdf,
    render_table,
    render_text,
)
from agent_project.printing.spool import PrintJob
from agent_project.printing.status import fetch_job_status, problem_sentence
from agent_project.printing.tool_args import (
    CancelPrintJobArgs,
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
    TOOL_CANCEL_PRINT_JOB: CancelPrintJobArgs,
}
PRINT_TOOL_NAMES = frozenset(_ARGS)
_DESCRIPTIONS = {
    TOOL_LIST_PRINTERS: (
        "List printers: queue, name, default, state (idle|printing|stopped|"
        "unreachable|unknown) and problems in plain English."
    ),
    TOOL_PREPARE_PRINT: (
        "Render an image, PDF, DOCX, text, markdown, CSV/XLSX range or inline "
        "text/table to a PDF with a preview card. It prints nothing."
    ),
    TOOL_PRINT_DOCUMENT: (
        "Send a prepared document. Shows the print card; the owner allows or "
        "cancels there. Call it right after prepare_print, without asking the "
        "owner in text first. If it fails, say why; never try another printer "
        "unless the owner asks."
    ),
    TOOL_CANCEL_PRINT_JOB: (
        "Cancel a queued job this app sent (job_id from print_document). "
        "Asks the owner."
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
    warning = _printer_warning(printer)
    extra = {"warning": warning} if warning else {}
    spool = checks.printing.spool
    source_key = args.source or args.title
    if source_key in checks.failed_print_sources:
        return observation(STATUS_DENIED, SECOND_PRINTER_REFUSED)
    earlier = spool.get(checks.prepared_prints.get((source_key, printer.name), ""))
    if earlier is not None and not earlier.sent:
        return observation(
            STATUS_OK,
            _prepared_text(
                earlier.pages, earlier.paper, printer.display_name, earlier.print_id
            ),
            print_id=earlier.print_id,
            pages=earlier.pages,
            paper=earlier.paper,
            printer=printer.name,
            copies=earlier.copies,
            **extra,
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
            printer_name=printer.display_name,
            prepared_printer=printer.name,
            prepared_name=printer.display_name,
            copies=args.copies,
            source=source_key,
        )
    )
    checks.prepared_prints[(source_key, printer.name)] = print_id
    message = _prepared_text(rendered.pages, args.paper, printer.display_name, print_id)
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
        **extra,
    )


def _printer_warning(printer: Printer) -> str:
    """What is wrong with the printer now, in plain English; '' when nothing is."""
    if not printer.problems:
        return ""
    says = f" Printer says: {printer.message}" if printer.message else ""
    return f"{' '.join(printer.problems)}{says}"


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
    job.job_id = job_id
    message = (
        PRINT_SENT.format(printer=_shown(job), job_id=job_id)
        if job_id
        else PRINT_SENT_NO_ID.format(printer=_shown(job))
    )
    watched = _watch(job, checks) if job_id else None
    if watched is not None:
        return watched
    return _observe(job, STATUS_OK, message, job_id=job_id)


def _error_problems(keywords: tuple[str, ...]) -> list[Problem]:
    found: dict[str, Problem] = {}
    for keyword in keywords:
        if not is_error_reason(keyword):
            continue
        problem = problem_for(keyword)
        found.setdefault(problem.text, problem)
    return list(found.values())


def _watch(job: PrintJob, checks: PolicyState | None) -> ToolObservation | None:
    """One IPP read: the job's own state decides, never the printer's free text."""
    status = fetch_job_status(job.printer, job.job_id, job.pdf_path.parent)
    if not status.known:
        return None
    job_errors = _error_problems(status.job_reasons)
    printer_errors = _error_problems(status.reasons)
    if status.state in JOB_ENDED_STATES or job_errors:
        sentence = problem_sentence(job_errors or printer_errors)
        return _failed(job, checks, sentence or JOB_ENDED.format(state=status.state))
    if status.state == JOB_DONE_STATE:
        message = PRINT_DONE.format(printer=_shown(job), job_id=job.job_id)
        return _observe(job, STATUS_OK, message, job_id=job.job_id)
    if status.state in JOB_QUEUE_PROBLEM_STATES and printer_errors:
        sentence = problem_sentence(printer_errors)
        job.queued = True
        message = PRINT_QUEUED.format(
            printer=_shown(job), job_id=job.job_id, problem=sentence
        )
        extra = {"printer_message": status.message} if status.message else {}
        return _observe(
            job,
            STATUS_OK,
            message,
            job_id=job.job_id,
            queued=True,
            problem=sentence,
            **extra,
        )
    return None


def cancel_job(job: PrintJob) -> ToolObservation:
    """`cancel <job id>` for one job this app sent; never `cancel -a`."""
    try:
        done = subprocess.run(
            [CANCEL, job.job_id],
            capture_output=True,
            text=True,
            timeout=COMMAND_TIMEOUT_S,
            env=command_env(),
            check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as error:
        return observation(
            STATUS_INVALID, CANCEL_FAILED.format(job_id=job.job_id, reason=error)
        )
    if done.returncode != 0:
        reason = (done.stderr or done.stdout).strip() or str(done.returncode)
        return observation(
            STATUS_INVALID, CANCEL_FAILED.format(job_id=job.job_id, reason=reason)
        )
    job.queued = False
    job.result = JOB_CANCELLED.format(job_id=job.job_id)
    return observation(STATUS_OK, job.result, job_id=job.job_id)


def _cancel_print_job(
    args: CancelPrintJobArgs, gate: ConfirmationGate, checks: PolicyState
) -> ToolObservation:
    job = checks.printing.spool.by_job_id(args.job_id)
    if job is None:
        return observation(STATUS_NOT_FOUND, NOT_OUR_JOB.format(job_id=args.job_id))
    blocked = checks.sensitive_block()
    if blocked is not None:
        return blocked
    return run_gated(
        TOOL_CANCEL_PRINT_JOB,
        f"{CANCEL_SUBJECT_PREFIX}{job.job_id}",
        gate,
        lambda: cancel_job(job),
    )


def _failed(job: PrintJob, checks: PolicyState | None, reason: str) -> ToolObservation:
    if checks is not None:
        checks.failed_print_sources.add(job.source)
    message = f"{PRINT_FAILED.format(reason=reason)} {NOT_PRINTED}"
    return _observe(job, STATUS_INVALID, message)


def _shown(job: PrintJob) -> str:
    """The name the owner sees; the queue name when no display name was stored."""
    return job.printer_name or job.printer


def _prepared_text(pages: int, paper: str, printer: str, print_id: str) -> str:
    return PREPARED.format(pages=pages, paper=paper, printer=printer, print_id=print_id)


def _observe(
    job: PrintJob, status: str, message: str, **extra: object
) -> ToolObservation:
    """A print_document result naming the queue and the display name actually used."""
    if job.prepared_printer and job.printer != job.prepared_printer:
        prepared = job.prepared_name or job.prepared_printer
        note = OWNER_CHANGED.format(chosen=_shown(job), prepared=prepared)
        message = f"{message} {note}"
        extra["printer_changed_by_owner"] = True
    unit = "copy" if job.copies == 1 else "copies"
    approved = APPROVED_ON_CARD.format(
        printer=_shown(job), copies=job.copies, unit=unit, paper=job.paper
    )
    message = f"{message} {approved}"
    job.result = message
    return observation(
        status,
        message,
        printer=job.printer,
        printer_name=_shown(job),
        copies=job.copies,
        paper=job.paper,
        approved_by_owner=True,
        **extra,
    )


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
    if name == TOOL_CANCEL_PRINT_JOB:
        return _cancel_print_job(args, gate, checks)
    return _print_document(args, gate, checks)
