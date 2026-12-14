"""Tool schemas and dispatch. Arguments are validated at the call site."""

import json
from typing import Any

import openai
from pydantic import ValidationError

from agent_project.bluetooth.tools import BT_TOOL_NAMES, bt_specs, run_bt_tool
from agent_project.confirm import ConfirmationGate, run_gated
from agent_project.consts import (
    DESK_MCP_SUBJECT,
    FACTS_SKIP_FRAMES,
    INTERACTIVE_DISABLED_MESSAGE,
    MCP_CALL_SUBJECT,
    SENSITIVE_TOOLS,
    STATUS_DENIED,
    STATUS_INVALID,
    STATUS_OK,
    TOOL_ADD_MCP_SERVER,
    TOOL_ASK_CORPUS,
    TOOL_CALL_MCP_TOOL,
    TOOL_CHECK_MCP_SERVER,
    TOOL_CREATE_FILE,
    TOOL_CREATE_NOTE,
    TOOL_DELETE_FILE,
    TOOL_DESK_MCP_STATUS,
    TOOL_EMPTY_TRASH,
    TOOL_EXTRACT_FRAMES,
    TOOL_IMAGE_FACTS,
    TOOL_INSPECT_IMAGE,
    TOOL_LIST_MCP_SERVERS,
    TOOL_LIST_MCP_TOOLS,
    TOOL_LIST_NOTES,
    TOOL_LIST_STORE,
    TOOL_LIST_TRASH,
    TOOL_READ_CALENDAR,
    TOOL_READ_CLOCK,
    TOOL_READ_FILE,
    TOOL_READ_NOTE,
    TOOL_REMOVE_MCP_SERVER,
    TOOL_REMOVE_NOTE,
    TOOL_RENAME_FILE,
    TOOL_RUN_SHELL,
    TOOL_SEARCH_STORE,
    TOOL_SET_DESK_MCP,
    TOOL_SHOW_INTERACTIVE,
    TOOL_SHOW_WIDGET,
    TOOL_TRASH_FILE,
    TOOL_UPDATE_MCP_SERVER,
    TOOL_UPDATE_NOTE,
    TOOL_WIDGET_HELP,
    TOOL_WRITE_TEXT_FILE,
    WIDGET_NO_KEYS_NOTE,
)
from agent_project.corpus_tool import ask_corpus
from agent_project.devices.tools import (
    DEVICE_TOOL_NAMES,
    device_specs,
    run_device_tool,
)
from agent_project.documents.tools import (
    DOCUMENT_TOOL_NAMES,
    document_specs,
    run_document_tool,
)
from agent_project.interactive import compile_interactive
from agent_project.llm import ModelClient
from agent_project.mcp_client import (
    add_mcp_server,
    call_mcp_tool,
    check_mcp_server,
    list_mcp_servers,
    list_mcp_tools,
    remove_mcp_server,
    update_mcp_server,
)
from agent_project.mcp_service import desk_mcp_status, set_desk_mcp
from agent_project.models import (
    AddMcpServerArgs,
    AskCorpusArgs,
    CallMcpToolArgs,
    CheckMcpServerArgs,
    CreateFileArgs,
    CreateNoteArgs,
    DeleteFileArgs,
    DeskMcpStatusArgs,
    EmptyTrashArgs,
    ExtractFramesArgs,
    ImageFactsArgs,
    InspectImageArgs,
    ListMcpServersArgs,
    ListMcpToolsArgs,
    ListNotesArgs,
    ListStoreArgs,
    ListTrashArgs,
    ReadCalendarArgs,
    ReadClockArgs,
    ReadFileArgs,
    ReadNoteArgs,
    RemoveMcpServerArgs,
    RemoveNoteArgs,
    RenameFileArgs,
    RunShellArgs,
    SearchStoreArgs,
    SetDeskMcpArgs,
    ShowInteractiveArgs,
    ShowWidgetArgs,
    TrashFileArgs,
    UpdateMcpServerArgs,
    UpdateNoteArgs,
    WidgetHelpArgs,
    WriteTextFileArgs,
)
from agent_project.mounts import Store, StorePathError
from agent_project.note_drawer import (
    create_note,
    list_notes,
    read_note,
    remove_note,
    update_note,
)
from agent_project.policy import PolicyState, injection_text
from agent_project.ports.tools import PORT_TOOL_NAMES, port_specs, run_port_tool
from agent_project.printing.tools import PRINT_TOOL_NAMES, print_specs, run_print_tool
from agent_project.results import ToolObservation, observation
from agent_project.shell_tool import run_shell
from agent_project.store_tools import list_store, read_file, search_store
from agent_project.time_tools import read_calendar, read_clock
from agent_project.video_tool import extract_frames, is_video_frame_path
from agent_project.vision_tools import inspect_image, record_image_facts
from agent_project.widget_check import (
    format_errors,
    normalisation_notes,
    validate_spec,
)
from agent_project.widget_help import help_text, load_example
from agent_project.write_tools import (
    create_file,
    delete_file,
    empty_trash,
    list_trash,
    rename_file,
    trash_file,
    write_text_file,
)

TOOL_SPECS: list[dict[str, Any]] = [
    openai.pydantic_function_tool(
        ListStoreArgs,
        name=TOOL_LIST_STORE,
        description="List files under a virtual store path such as /data.",
    ),
    openai.pydantic_function_tool(
        SearchStoreArgs,
        name=TOOL_SEARCH_STORE,
        description="Search mounted stores by file name or text content.",
    ),
    openai.pydantic_function_tool(
        AskCorpusArgs,
        name=TOOL_ASK_CORPUS,
        description=(
            "Ask the bundled reference documents a factual question. The answer "
            "quotes retrieved text with its sources, or says nothing was found."
        ),
    ),
    openai.pydantic_function_tool(
        ExtractFramesArgs,
        name=TOOL_EXTRACT_FRAMES,
        description=(
            "Save one labelled frame grid from a video, plus the single frames. "
            "Inspect the grid first. Open one frame only for a detail. "
            "Do not call image_facts on these images."
        ),
    ),
    openai.pydantic_function_tool(
        ReadFileArgs,
        name=TOOL_READ_FILE,
        description="Read a text file by virtual path.",
    ),
    openai.pydantic_function_tool(
        InspectImageArgs,
        name=TOOL_INSPECT_IMAGE,
        description=(
            "Load a local image from a virtual path so the next step can see it."
        ),
    ),
    openai.pydantic_function_tool(
        ImageFactsArgs,
        name=TOOL_IMAGE_FACTS,
        description="Record a short typed list of facts from a visible image.",
    ),
    openai.pydantic_function_tool(
        CreateFileArgs,
        name=TOOL_CREATE_FILE,
        description="Create a new text file at a virtual path if it does not exist.",
    ),
    openai.pydantic_function_tool(
        WriteTextFileArgs,
        name=TOOL_WRITE_TEXT_FILE,
        description=(
            "Change an existing .md or .txt file. append adds text; "
            "replace overwrites it and keeps a .bak. create_document "
            "only makes new .docx files."
        ),
    ),
    openai.pydantic_function_tool(
        RenameFileArgs,
        name=TOOL_RENAME_FILE,
        description="Rename a mounted file to another free virtual path.",
    ),
    openai.pydantic_function_tool(
        DeleteFileArgs,
        name=TOOL_DELETE_FILE,
        description=(
            "Request permanent delete of a text or image file, or of a folder "
            "and everything inside it. Python asks the owner. Nothing is "
            "deleted until status is ok."
        ),
    ),
    openai.pydantic_function_tool(
        ListTrashArgs,
        name=TOOL_LIST_TRASH,
        description="List files and folders in /trash. Read only. Hides sidecars.",
    ),
    openai.pydantic_function_tool(
        TrashFileArgs,
        name=TOOL_TRASH_FILE,
        description=(
            "Request moving a text or image file, or a folder, into /trash. "
            "Python asks the owner. Use when the owner says trash, bin, or "
            "move to trash. Nothing moves until status is ok. The path in "
            "the result is the location in /trash."
        ),
    ),
    openai.pydantic_function_tool(
        EmptyTrashArgs,
        name=TOOL_EMPTY_TRASH,
        description=(
            "Request permanent removal of everything in /trash. Python asks "
            "the owner and the grant names how many items. Nothing is "
            "removed until status is ok."
        ),
    ),
    openai.pydantic_function_tool(
        RunShellArgs,
        name=TOOL_RUN_SHELL,
        description=(
            "Run one program (ls, cat, head, tail, wc, grep, rg, find, sort, "
            "uniq, diff, stat, file, date) in a mounted folder. No pipes or "
            "redirection. Other programs need the owner's confirmation; "
            "rm, network tools, and interpreters are denied."
        ),
    ),
    openai.pydantic_function_tool(
        ReadClockArgs,
        name=TOOL_READ_CLOCK,
        description="Read local date, time, timezone, ISO stamps, and unix time.",
    ),
    openai.pydantic_function_tool(
        ReadCalendarArgs,
        name=TOOL_READ_CALENDAR,
        description="Read a month calendar grid. Defaults to the local month.",
    ),
    openai.pydantic_function_tool(
        ListNotesArgs,
        name=TOOL_LIST_NOTES,
        description="List notes in the /notes drawer. Optional kind filter.",
    ),
    openai.pydantic_function_tool(
        ReadNoteArgs,
        name=TOOL_READ_NOTE,
        description="Read one note from the /notes drawer by virtual path.",
    ),
    openai.pydantic_function_tool(
        CreateNoteArgs,
        name=TOOL_CREATE_NOTE,
        description=(
            "Create a /notes drawer note: quick, labeled, datetime, "
            "checklist, or other."
        ),
    ),
    openai.pydantic_function_tool(
        UpdateNoteArgs,
        name=TOOL_UPDATE_NOTE,
        description="Change label or body of an existing /notes drawer note.",
    ),
    openai.pydantic_function_tool(
        RemoveNoteArgs,
        name=TOOL_REMOVE_NOTE,
        description=("Request delete of a /notes drawer note. Python asks the owner."),
    ),
    openai.pydantic_function_tool(
        DeskMcpStatusArgs,
        name=TOOL_DESK_MCP_STATUS,
        description="Report whether the local desk MCP server is running.",
    ),
    openai.pydantic_function_tool(
        SetDeskMcpArgs,
        name=TOOL_SET_DESK_MCP,
        description="Start or stop the local desk MCP server on this machine.",
    ),
    openai.pydantic_function_tool(
        ListMcpServersArgs,
        name=TOOL_LIST_MCP_SERVERS,
        description="List MCP servers the agent is allowed to call.",
    ),
    openai.pydantic_function_tool(
        ListMcpToolsArgs,
        name=TOOL_LIST_MCP_TOOLS,
        description="List tools exposed by one configured MCP server.",
    ),
    openai.pydantic_function_tool(
        CallMcpToolArgs,
        name=TOOL_CALL_MCP_TOOL,
        description="Call one tool on a configured MCP server by name.",
    ),
    openai.pydantic_function_tool(
        AddMcpServerArgs,
        name=TOOL_ADD_MCP_SERVER,
        description=(
            "Add an MCP server. stdio needs a command. http needs a URL. "
            "Servers from MCP_SERVERS stay locked."
        ),
    ),
    openai.pydantic_function_tool(
        UpdateMcpServerArgs,
        name=TOOL_UPDATE_MCP_SERVER,
        description=(
            "Change one unlocked MCP server. Blank fields keep the current value."
        ),
    ),
    openai.pydantic_function_tool(
        RemoveMcpServerArgs,
        name=TOOL_REMOVE_MCP_SERVER,
        description="Remove one unlocked MCP server. Locked and desk servers stay.",
    ),
    openai.pydantic_function_tool(
        CheckMcpServerArgs,
        name=TOOL_CHECK_MCP_SERVER,
        description="Check whether one MCP server is up and list the tools it exposes.",
    ),
    openai.pydantic_function_tool(
        WidgetHelpArgs,
        name=TOOL_WIDGET_HELP,
        description=(
            "Read the widget spec reference, or one complete working example "
            "(counter, form, guess, snake, timer, tic_tac_toe). Use it before "
            "show_widget for anything with a timer, keys or a grid."
        ),
    ),
    openai.pydantic_function_tool(
        ShowWidgetArgs,
        name=TOOL_SHOW_WIDGET,
        description=(
            "Show a small native widget in the chat (counter, game, form, "
            "converter). Describe it as data: state plus a tree of nodes. "
            "Python validates it and returns invalid with exact locations "
            "when something is wrong. Do not paste the spec into the answer."
        ),
    ),
    openai.pydantic_function_tool(
        ShowInteractiveArgs,
        name=TOOL_SHOW_INTERACTIVE,
        description=(
            "Show a clickable widget in the chat. "
            "Define one textual Widget subclass. "
            "Import Button, Static, and Label from textual.widgets. "
            "Import rows from textual.containers. "
            "A button id may be the symbol the owner sees, such as 7 or +. "
            "eval() can only do arithmetic. "
            "The code stays hidden until the owner presses Show code. "
            "Do not paste the code into the answer."
        ),
    ),
]


def specs_for(policy: PolicyState) -> list[dict[str, Any]]:
    """Tool specs the model may see. Switched-off tools are hidden."""
    specs = TOOL_SPECS
    if not policy.allow_interactive:
        specs = [
            spec for spec in specs if spec["function"]["name"] != TOOL_SHOW_INTERACTIVE
        ]
    if policy.devices is not None:
        specs = [*specs, *device_specs(policy.devices.hub)]
    if policy.ports is not None:
        specs = [*specs, *port_specs()]
    if policy.bluetooth is not None:
        specs = [*specs, *bt_specs()]
    if policy.printing is not None:
        specs = [*specs, *print_specs()]
    if policy.documents:
        specs = [*specs, *document_specs()]
    return specs


def _blocked_marker(result: ToolObservation) -> str | None:
    """The injection marker Python found in recorded facts, if it blocked them."""
    if result.status != STATUS_DENIED:
        return None
    try:
        marker = json.loads(result.text).get("marker")
    except json.JSONDecodeError:
        return None
    return marker if isinstance(marker, str) else None


def _parse_args(model, arguments: str | dict[str, Any]):
    if isinstance(arguments, dict):
        return model.model_validate(arguments)
    return model.model_validate_json(arguments)


def execute_tool(
    store: Store,
    name: str,
    arguments: str | dict[str, Any],
    gate: ConfirmationGate | None = None,
    policy: PolicyState | None = None,
    *,
    client: ModelClient | None = None,
    model_calls: int = 0,
) -> ToolObservation:
    """Run one named tool. Errors stay user-facing and use virtual paths.

    `client` and `model_calls` let ask_corpus use the agent's own model for at
    most that many extra model steps.
    """
    confirm = gate or ConfirmationGate()
    checks = policy or PolicyState(require_inspect=False)
    try:
        if name in DEVICE_TOOL_NAMES:
            return run_device_tool(name, arguments, confirm, checks)
        if name in PORT_TOOL_NAMES:
            return run_port_tool(name, arguments, confirm, checks)
        if name in BT_TOOL_NAMES:
            return run_bt_tool(name, arguments, confirm, checks)
        if name in PRINT_TOOL_NAMES:
            return run_print_tool(name, arguments, store, confirm, checks)
        if name in DOCUMENT_TOOL_NAMES:
            return run_document_tool(name, arguments, store, confirm, checks)
        if name in SENSITIVE_TOOLS:
            blocked = checks.sensitive_block()
            if blocked is not None:
                return blocked
        if name == TOOL_LIST_STORE:
            args = _parse_args(ListStoreArgs, arguments)
            return list_store(store, args.path)
        if name == TOOL_SEARCH_STORE:
            args = _parse_args(SearchStoreArgs, arguments)
            return search_store(store, args.query)
        if name == TOOL_EXTRACT_FRAMES:
            args = _parse_args(ExtractFramesArgs, arguments)
            return extract_frames(store, args.path, args.count)
        if name == TOOL_ASK_CORPUS:
            args = _parse_args(AskCorpusArgs, arguments)
            return ask_corpus(args.question, client=client, max_calls=model_calls)
        if name == TOOL_READ_FILE:
            args = _parse_args(ReadFileArgs, arguments)
            result = read_file(store, args.path)
            marker = injection_text(result.text) if result.status == STATUS_OK else None
            if marker is not None:
                checks.taint(marker)
            return result
        if name == TOOL_INSPECT_IMAGE:
            args = _parse_args(InspectImageArgs, arguments)
            result = inspect_image(store, args.path)
            if result.virtual_path:
                checks.mark_inspected(result.virtual_path)
            return result
        if name == TOOL_IMAGE_FACTS:
            args = _parse_args(ImageFactsArgs, arguments)
            if is_video_frame_path(args.path):
                return observation(
                    STATUS_OK,
                    FACTS_SKIP_FRAMES,
                    virtual_path=args.path,
                )
            blocked = checks.facts_block(args.path)
            if blocked is not None:
                return blocked
            result = record_image_facts(store, args)
            marker = _blocked_marker(result)
            if marker is not None:
                checks.taint(marker)
            return result
        if name == TOOL_CREATE_FILE:
            args = _parse_args(CreateFileArgs, arguments)
            return create_file(store, args.path, args.body)
        if name == TOOL_WRITE_TEXT_FILE:
            args = _parse_args(WriteTextFileArgs, arguments)
            return write_text_file(
                store, args.path, args.content, args.mode, confirm, checks
            )
        if name == TOOL_RENAME_FILE:
            args = _parse_args(RenameFileArgs, arguments)
            return rename_file(store, args.path, args.new_path)
        if name == TOOL_DELETE_FILE:
            args = _parse_args(DeleteFileArgs, arguments)
            return delete_file(store, args.path, confirm)
        if name == TOOL_LIST_TRASH:
            _parse_args(ListTrashArgs, arguments or {})
            return list_trash(store)
        if name == TOOL_TRASH_FILE:
            args = _parse_args(TrashFileArgs, arguments)
            return trash_file(store, args.path, confirm)
        if name == TOOL_EMPTY_TRASH:
            _parse_args(EmptyTrashArgs, arguments or {})
            return empty_trash(store, confirm)
        if name == TOOL_RUN_SHELL:
            args = _parse_args(RunShellArgs, arguments)
            return run_shell(store, args.command, args.cwd, confirm)
        if name == TOOL_READ_CLOCK:
            _parse_args(ReadClockArgs, arguments or {})
            return read_clock()
        if name == TOOL_READ_CALENDAR:
            args = _parse_args(ReadCalendarArgs, arguments or {})
            return read_calendar(args.year, args.month)
        if name == TOOL_LIST_NOTES:
            args = _parse_args(ListNotesArgs, arguments or {})
            return list_notes(store, args.kind)
        if name == TOOL_READ_NOTE:
            args = _parse_args(ReadNoteArgs, arguments)
            return read_note(store, args.path)
        if name == TOOL_CREATE_NOTE:
            args = _parse_args(CreateNoteArgs, arguments)
            return create_note(
                store,
                args.kind,
                name=args.name,
                label=args.label,
                body=args.body,
                items=args.items or None,
            )
        if name == TOOL_UPDATE_NOTE:
            args = _parse_args(UpdateNoteArgs, arguments)
            return run_gated(
                name,
                args.path,
                confirm,
                lambda: update_note(
                    store,
                    args.path,
                    label=args.label,
                    body=args.body,
                    items=args.items or None,
                ),
            )
        if name == TOOL_REMOVE_NOTE:
            args = _parse_args(RemoveNoteArgs, arguments)
            return remove_note(store, args.path, confirm)
        if name == TOOL_DESK_MCP_STATUS:
            _parse_args(DeskMcpStatusArgs, arguments or {})
            return desk_mcp_status()
        if name == TOOL_SET_DESK_MCP:
            args = _parse_args(SetDeskMcpArgs, arguments)
            state = "on" if args.enabled else "off"
            return run_gated(
                name,
                DESK_MCP_SUBJECT.format(state=state),
                confirm,
                lambda: set_desk_mcp(args.enabled),
            )
        if name == TOOL_LIST_MCP_SERVERS:
            _parse_args(ListMcpServersArgs, arguments or {})
            return list_mcp_servers()
        if name == TOOL_LIST_MCP_TOOLS:
            args = _parse_args(ListMcpToolsArgs, arguments)
            return list_mcp_tools(args.server)
        if name == TOOL_CALL_MCP_TOOL:
            args = _parse_args(CallMcpToolArgs, arguments)
            return run_gated(
                name,
                MCP_CALL_SUBJECT.format(server=args.server, tool=args.tool),
                confirm,
                lambda: call_mcp_tool(args.server, args.tool, args.arguments_json),
            )
        if name == TOOL_ADD_MCP_SERVER:
            args = _parse_args(AddMcpServerArgs, arguments)
            return run_gated(
                name,
                args.name,
                confirm,
                lambda: add_mcp_server(
                    args.name,
                    args.transport,
                    args.command,
                    args.args_json,
                    args.cwd,
                    args.url,
                ),
            )
        if name == TOOL_UPDATE_MCP_SERVER:
            args = _parse_args(UpdateMcpServerArgs, arguments)
            return run_gated(
                name,
                args.name,
                confirm,
                lambda: update_mcp_server(
                    args.name,
                    args.new_name,
                    args.transport,
                    args.command,
                    args.args_json,
                    args.cwd,
                    args.url,
                ),
            )
        if name == TOOL_REMOVE_MCP_SERVER:
            args = _parse_args(RemoveMcpServerArgs, arguments)
            return run_gated(
                name, args.name, confirm, lambda: remove_mcp_server(args.name)
            )
        if name == TOOL_CHECK_MCP_SERVER:
            args = _parse_args(CheckMcpServerArgs, arguments)
            return check_mcp_server(args.name)
        if name == TOOL_WIDGET_HELP:
            args = _parse_args(WidgetHelpArgs, arguments)
            return observation(
                STATUS_OK, help_text(args.topic, args.full), topic=args.topic
            )
        if name == TOOL_SHOW_WIDGET:
            args = _parse_args(ShowWidgetArgs, arguments)
            raw = args.spec
            if raw is None and args.example is not None:
                raw = load_example(args.example)
            if raw is None:
                return observation(
                    STATUS_INVALID, "Give either spec or an example name."
                )
            if isinstance(raw, dict):
                raw = {**raw, "title": args.title}
            _spec, errors = validate_spec(raw)
            if errors:
                return observation(STATUS_INVALID, format_errors(errors), errors=errors)
            notes = normalisation_notes(raw)
            controls = list(_spec.keys) if _spec is not None else []
            note = {} if controls else {"note": WIDGET_NO_KEYS_NOTE}
            return observation(
                STATUS_OK,
                " ".join(
                    [
                        f"Widget ready: {args.title}. The owner sees it in the chat.",
                        *notes,
                    ]
                ),
                title=args.title,
                controls=controls,
                **note,
            )
        if name == TOOL_SHOW_INTERACTIVE:
            if not checks.allow_interactive:
                return observation(STATUS_DENIED, INTERACTIVE_DISABLED_MESSAGE)
            args = _parse_args(ShowInteractiveArgs, arguments)
            _widget, error = compile_interactive(args.code)
            if error:
                return observation(STATUS_INVALID, error)
            return observation(
                STATUS_OK,
                (
                    f"Interactive widget ready: {args.title}. "
                    "The owner sees it in the chat. The code stays hidden."
                ),
                title=args.title,
            )
    except (StorePathError, ValidationError, ValueError, OSError) as error:
        return ToolObservation(text=f"Tool error: {error}")

    return ToolObservation(text=f"Tool error: unknown tool {name}.")
