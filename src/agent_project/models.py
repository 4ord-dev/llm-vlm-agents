"""Pydantic argument schemas for the course tools."""

from typing import Any, Literal

from pydantic import BaseModel, Field

from agent_project.consts import (
    DEFAULT_MOUNT_VIRTUAL,
    DEFAULT_VIDEO_FRAMES,
    MAX_CALENDAR_YEAR,
    MAX_CHECKLIST_ITEMS,
    MAX_FACT_LABEL_CHARS,
    MAX_FACT_VALUE_CHARS,
    MAX_FILE_BODY_CHARS,
    MAX_IMAGE_FACTS,
    MAX_INTERACTIVE_CODE_CHARS,
    MAX_INTERACTIVE_TITLE_CHARS,
    MAX_MCP_ARGS_CHARS,
    MAX_MCP_COMMAND_CHARS,
    MAX_MCP_CWD_CHARS,
    MAX_MCP_NAME_CHARS,
    MAX_MCP_TOOL_CHARS,
    MAX_MCP_URL_CHARS,
    MAX_NOTE_BODY_CHARS,
    MAX_NOTE_LABEL_CHARS,
    MAX_NOTE_NAME_CHARS,
    MAX_QUERY_CHARS,
    MAX_QUESTION_CHARS,
    MAX_VIDEO_FRAMES,
    MAX_VIRTUAL_PATH_CHARS,
    MIN_CALENDAR_YEAR,
    NOTES_MOUNT_VIRTUAL,
    SHELL_MAX_COMMAND_CHARS,
    WIDGET_MAX_TITLE_CHARS,
)


class ListStoreArgs(BaseModel):
    """List files under a virtual store path."""

    path: str = Field(
        default=DEFAULT_MOUNT_VIRTUAL,
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path to list, for example /data.",
    )


class SearchStoreArgs(BaseModel):
    """Search file names and text under mounted stores."""

    query: str = Field(
        min_length=1,
        max_length=MAX_QUERY_CHARS,
        description="Case-insensitive text to match in virtual paths or file text.",
    )


class ReadFileArgs(BaseModel):
    """Read a text file by virtual path."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of a text file, for example /data/inbox.md.",
    )


class InspectImageArgs(BaseModel):
    """Load a local image so the next step can see it."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of an image, for example /data/screen.png.",
    )


class ImageFact(BaseModel):
    """One typed field read from a visible image."""

    label: str = Field(min_length=1, max_length=MAX_FACT_LABEL_CHARS)
    value: str = Field(min_length=1, max_length=MAX_FACT_VALUE_CHARS)


class CreateFileArgs(BaseModel):
    """Create a new text file. Notes belong in /notes via create_note."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of the new file, for example /data/errand.txt.",
    )
    body: str = Field(
        min_length=1,
        max_length=MAX_FILE_BODY_CHARS,
        description="Text to write into the new file.",
    )


class WriteTextFileArgs(BaseModel):
    """Append to or replace an existing .md or .txt file."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of an existing .md or .txt file.",
    )
    content: str = Field(
        min_length=1,
        max_length=MAX_FILE_BODY_CHARS,
        description="Text to append, or the full new text when mode is replace.",
    )
    mode: Literal["append", "replace"] = Field(
        description="append adds text. replace overwrites the file and keeps a .bak.",
    )


class RenameFileArgs(BaseModel):
    """Rename a mounted file to another virtual path."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of the existing file.",
    )
    new_path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path to move the file to.",
    )


class DeleteFileArgs(BaseModel):
    """Request a permanent delete. Python asks the owner before it runs."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description=(
            "Virtual path of a text or image file, or a folder, to delete "
            "forever. A folder takes its contents with it."
        ),
    )


class TrashFileArgs(BaseModel):
    """Request a move into /trash. Python asks the owner before it runs."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description=(
            "Virtual path of a text or image file, or a folder, to move "
            "into /trash. Recoverable. A folder takes its contents with it."
        ),
    )


class ListTrashArgs(BaseModel):
    """Read the names in /trash. No arguments."""


class EmptyTrashArgs(BaseModel):
    """Request emptying /trash. Python asks the owner and names the count."""


class ReadClockArgs(BaseModel):
    """Current local date, time, timezone, and unix timestamps."""


class ReadCalendarArgs(BaseModel):
    """Month calendar grid. Defaults to the local month."""

    year: int | None = Field(
        default=None,
        ge=MIN_CALENDAR_YEAR,
        le=MAX_CALENDAR_YEAR,
        description="Four-digit year. Omit to use the local year.",
    )
    month: int | None = Field(
        default=None,
        ge=1,
        le=12,
        description="Month 1-12. Omit to use the local month.",
    )


class ListNotesArgs(BaseModel):
    """List notes in the /notes drawer."""

    kind: str = Field(
        default="",
        max_length=MAX_NOTE_NAME_CHARS,
        description="Optional kind: quick, labeled, datetime, checklist, or other.",
    )


class ReadNoteArgs(BaseModel):
    """Read one drawer note by virtual path."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path under /notes, for example /notes/quick/quick-1.md.",
    )


class CreateNoteArgs(BaseModel):
    """Create a note in the /notes drawer."""

    kind: str = Field(
        min_length=1,
        max_length=MAX_NOTE_NAME_CHARS,
        description="quick, labeled, datetime, checklist, or other.",
    )
    name: str = Field(
        default="",
        max_length=MAX_NOTE_NAME_CHARS,
        description="File name without .md. Required for labeled notes.",
    )
    label: str = Field(
        default="",
        max_length=MAX_NOTE_LABEL_CHARS,
        description="Short display label.",
    )
    body: str = Field(
        default="",
        max_length=MAX_NOTE_BODY_CHARS,
        description="Note text. Required except for checklist notes.",
    )
    items: list[str] = Field(
        default_factory=list,
        max_length=MAX_CHECKLIST_ITEMS,
        description="Checklist rows. Used when kind is checklist.",
    )


class UpdateNoteArgs(BaseModel):
    """Change an existing /notes drawer note."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of the note to change.",
    )
    label: str = Field(
        default="",
        max_length=MAX_NOTE_LABEL_CHARS,
        description="New label. Leave empty to keep the current label.",
    )
    body: str = Field(
        default="",
        max_length=MAX_NOTE_BODY_CHARS,
        description="New body text. Leave empty to keep the current body.",
    )
    items: list[str] = Field(
        default_factory=list,
        max_length=MAX_CHECKLIST_ITEMS,
        description="Replacement checklist rows. Empty keeps the current items.",
    )


class RemoveNoteArgs(BaseModel):
    """Delete a drawer note after the owner confirms."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description=(
            f"Virtual path under {NOTES_MOUNT_VIRTUAL}, for example "
            f"{NOTES_MOUNT_VIRTUAL}/quick/errand.md."
        ),
    )


class DeskMcpStatusArgs(BaseModel):
    """Ask whether the local desk MCP server is running."""


class SetDeskMcpArgs(BaseModel):
    """Turn the local desk MCP server on or off."""

    enabled: bool = Field(description="True starts the server. False stops it.")


class ListMcpServersArgs(BaseModel):
    """List MCP servers this agent can call."""


class ListMcpToolsArgs(BaseModel):
    """List tools on one configured MCP server."""

    server: str = Field(
        min_length=1,
        max_length=MAX_MCP_NAME_CHARS,
        description="Server name from list_mcp_servers, for example ping.",
    )


class CallMcpToolArgs(BaseModel):
    """Call one tool on a configured MCP server."""

    server: str = Field(
        min_length=1,
        max_length=MAX_MCP_NAME_CHARS,
        description="Server name from list_mcp_servers.",
    )
    tool: str = Field(
        min_length=1,
        max_length=MAX_MCP_TOOL_CHARS,
        description="Tool name from list_mcp_tools.",
    )
    arguments_json: str = Field(
        default="{}",
        max_length=MAX_MCP_ARGS_CHARS,
        description="JSON object of tool arguments. Use {} when there are none.",
    )


class AddMcpServerArgs(BaseModel):
    """Add one stdio or http MCP server."""

    name: str = Field(
        min_length=1,
        max_length=MAX_MCP_NAME_CHARS,
        description="Short name. Letters, digits, _ or -. Not desk.",
    )
    transport: str = Field(
        description="stdio launches a local command. http calls a URL.",
    )
    command: str = Field(
        default="",
        max_length=MAX_MCP_COMMAND_CHARS,
        description="Executable for stdio. Leave empty for http.",
    )
    args_json: str = Field(
        default="[]",
        max_length=MAX_MCP_ARGS_CHARS,
        description=(
            'JSON list of arguments, for example ["-m", "agent_project.mcp_ping"].'
        ),
    )
    cwd: str = Field(
        default="",
        max_length=MAX_MCP_CWD_CHARS,
        description="Working directory for stdio. Leave empty to inherit.",
    )
    url: str = Field(
        default="",
        max_length=MAX_MCP_URL_CHARS,
        description=(
            "http:// or https:// URL for an http server. Leave empty for stdio."
        ),
    )


class UpdateMcpServerArgs(BaseModel):
    """Change one unlocked MCP server. Blank fields keep the current value."""

    name: str = Field(
        min_length=1,
        max_length=MAX_MCP_NAME_CHARS,
        description="Current server name from list_mcp_servers.",
    )
    new_name: str = Field(
        default="",
        max_length=MAX_MCP_NAME_CHARS,
        description="New name. Leave empty to keep the current name.",
    )
    transport: str = Field(
        default="",
        description="stdio or http. Leave empty to keep the current transport.",
    )
    command: str = Field(
        default="",
        max_length=MAX_MCP_COMMAND_CHARS,
        description="New stdio command. Leave empty to keep the current command.",
    )
    args_json: str = Field(
        default="",
        max_length=MAX_MCP_ARGS_CHARS,
        description=(
            "JSON list of arguments. Leave empty to keep the current arguments."
        ),
    )
    cwd: str = Field(
        default="",
        max_length=MAX_MCP_CWD_CHARS,
        description="New working directory. Leave empty to keep the current one.",
    )
    url: str = Field(
        default="",
        max_length=MAX_MCP_URL_CHARS,
        description="New http URL. Leave empty to keep the current URL.",
    )


class RemoveMcpServerArgs(BaseModel):
    """Remove one unlocked MCP server."""

    name: str = Field(
        min_length=1,
        max_length=MAX_MCP_NAME_CHARS,
        description="Server name from list_mcp_servers. Locked servers stay.",
    )


class CheckMcpServerArgs(BaseModel):
    """See whether one MCP server accepts a connection."""

    name: str = Field(
        min_length=1,
        max_length=MAX_MCP_NAME_CHARS,
        description="Server name from list_mcp_servers, including desk.",
    )


class ShowInteractiveArgs(BaseModel):
    """Show a clickable widget in the chat. The source stays hidden."""

    title: str = Field(
        min_length=1,
        max_length=MAX_INTERACTIVE_TITLE_CHARS,
        description="Short label shown above the widget.",
    )
    code: str = Field(
        min_length=1,
        max_length=MAX_INTERACTIVE_CODE_CHARS,
        description=(
            "Python that defines class Interactive(textual.widget.Widget). "
            "Allowed imports: textual, random, math. "
            "No files, processes, or network. "
            "The chat hides this code until the owner presses Show code."
        ),
    )


class ImageFactsArgs(BaseModel):
    """Record a short typed list of facts from a visible image."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of the image these facts come from.",
    )
    facts: list[ImageFact] = Field(
        min_length=1,
        max_length=MAX_IMAGE_FACTS,
        description="Short list of label/value facts visible in the image.",
    )


class RunShellArgs(BaseModel):
    """Run one read-mostly program inside a mounted folder. No shell is used."""

    command: str = Field(
        min_length=1,
        max_length=SHELL_MAX_COMMAND_CHARS,
        description=(
            "One program and its arguments, for example: grep -rn TODO /data. "
            "No pipes, redirection, ;, &&, backticks or $(). Paths must be "
            "virtual (/data/...) or relative to cwd."
        ),
    )
    cwd: str = Field(
        default=DEFAULT_MOUNT_VIRTUAL,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual folder to run in, for example /data.",
    )


class AskCorpusArgs(BaseModel):
    """Ask the bundled reference corpus a factual question."""

    question: str = Field(
        min_length=1,
        max_length=MAX_QUESTION_CHARS,
        description="A self-contained question about the reference documents.",
    )


class ExtractFramesArgs(BaseModel):
    """Sample a few still frames from a video file in a mounted folder."""

    path: str = Field(
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description="Virtual path of the video, for example /data/clip.mp4.",
    )
    count: int = Field(
        default=DEFAULT_VIDEO_FRAMES,
        ge=1,
        le=MAX_VIDEO_FRAMES,
        description="How many evenly spaced frames to save.",
    )


class WidgetHelpArgs(BaseModel):
    """Read the widget spec reference or one complete example."""

    topic: Literal[
        "reference",
        "tick",
        "counter",
        "form",
        "guess",
        "snake",
        "timer",
        "tic_tac_toe",
    ] = Field(
        default="reference",
        description=(
            "reference, tick (timers and branching), or the name of a ready "
            "example to copy and adapt."
        ),
    )
    full: bool = Field(
        default=False,
        description="Return the complete example JSON (only to adapt it).",
    )


class ShowWidgetArgs(BaseModel):
    """Show a native widget in the chat, described as data."""

    title: str = Field(
        default="Widget",
        min_length=1,
        max_length=WIDGET_MAX_TITLE_CHARS,
        description="Short label shown above the widget.",
    )
    example: str | None = Field(
        default=None,
        description=(
            "Name of a ready widget (counter, form, guess, snake, timer, "
            "tic_tac_toe). Use it instead of spec when the owner asks for one."
        ),
    )
    spec: dict[str, Any] | str | None = Field(
        default=None,
        description=(
            "Widget spec object: state (dict of values) and root (a node). "
            "Optional tick (timer) and keys (keyboard). Node types: column, row, "
            "heading, text, button, input, slider, toggle, select, list, grid, "
            "canvas, progress, divider. Call widget_help for the full reference."
        ),
    )
