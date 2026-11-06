"""Pydantic argument schemas for the course tools."""

from pydantic import BaseModel, Field

from agent_project.consts import (
    DEFAULT_MOUNT_VIRTUAL,
    MAX_CALENDAR_YEAR,
    MAX_CHECKLIST_ITEMS,
    MAX_FACT_LABEL_CHARS,
    MAX_FACT_VALUE_CHARS,
    MAX_IMAGE_FACTS,
    MAX_NOTE_BODY_CHARS,
    MAX_NOTE_LABEL_CHARS,
    MAX_NOTE_NAME_CHARS,
    MAX_QUERY_CHARS,
    MAX_VIRTUAL_PATH_CHARS,
    MIN_CALENDAR_YEAR,
    NOTES_MOUNT_VIRTUAL,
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


class AddNoteArgs(BaseModel):
    """Create a note under /data/notes if it does not already exist."""

    name: str = Field(
        min_length=1,
        max_length=MAX_NOTE_NAME_CHARS,
        description="Note file name without .md, for example paper-order.",
    )
    body: str = Field(
        min_length=1,
        max_length=MAX_NOTE_BODY_CHARS,
        description="Text to store in the new note.",
    )


class DeleteFileArgs(BaseModel):
    """Request delete of a mounted file. Python asks the owner before it runs."""

    path: str = Field(
        min_length=1,
        max_length=MAX_VIRTUAL_PATH_CHARS,
        description=(
            "Virtual path of the file to delete, for example "
            "/data/notes/draft.md."
        ),
    )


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
