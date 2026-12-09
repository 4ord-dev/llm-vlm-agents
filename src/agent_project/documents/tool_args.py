"""Argument models of the document and spreadsheet tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from agent_project.documents.block_input import normalise_block
from agent_project.documents.constants import READ_PAGE_BLOCKS, READ_PAGE_ROWS
from agent_project.tool_input import clean_input

PAPER = Literal["A4", "A3", "Letter"]


class Block(BaseModel):
    """One piece of a document, in order."""

    type: Literal[
        "heading", "paragraph", "bullets", "numbered", "table", "page_break", "image"
    ]
    text: str | None = Field(default=None, description="Heading or paragraph text.")
    level: int = Field(default=1, ge=1, le=9, description="Heading level.")
    bold: bool = False
    italic: bool = False
    items: list[str] | None = Field(default=None, description="List items.")
    rows: list[list[str]] | None = Field(
        default=None, description="Table rows; the first is the header."
    )
    path: str | None = Field(default=None, description="Virtual path of an image.")

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return normalise_block(clean_input(data, ("items", "rows", "path"), ()))


class CreateDocumentArgs(BaseModel):
    """Create a new .docx file from blocks. An existing file is never replaced."""

    path: str = Field(
        description="Virtual path ending in .docx, e.g. /data/report.docx."
    )
    title: str | None = None
    blocks: list[Block]

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return clean_input(data, ("title",), ())


class ReadDocumentArgs(BaseModel):
    """Read a .docx file as numbered blocks."""

    path: str
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=READ_PAGE_BLOCKS, ge=1, le=READ_PAGE_BLOCKS)

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return clean_input(data, (), ("offset", "limit"))


class EditOp(BaseModel):
    """One change to a document."""

    op: Literal["append", "replace_text", "insert_after_heading", "delete_paragraph"]
    block: Block | None = Field(default=None, description="For append and insert.")
    find: str | None = None
    replace: str | None = None
    count: int | None = Field(
        default=None, ge=1, description="Replace at most this many."
    )
    heading: str | None = Field(default=None, description="For insert_after.")
    index: int | None = Field(
        default=None, ge=0, description="Block index from read_document."
    )

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return clean_input(data, ("block", "find", "heading", "index"), ("count",))


class EditDocumentArgs(BaseModel):
    """Change an existing .docx. Python asks the owner first."""

    path: str
    ops: list[EditOp] = Field(min_length=1)


class SheetSpec(BaseModel):
    """One sheet: a name and rows of cells. A cell starting with = is a formula."""

    name: str
    rows: list[list[str]]


class CreateSpreadsheetArgs(BaseModel):
    """Create a new .xlsx file. An existing file is never replaced."""

    path: str = Field(description="Virtual path ending in .xlsx.")
    sheets: list[SheetSpec] = Field(min_length=1)
    header: bool = Field(default=True, description="Make the first row bold.")


class ReadSheetArgs(BaseModel):
    """Read rows of a .xlsx or .csv file."""

    path: str
    sheet: str | None = None
    cell_range: str | None = Field(default=None, description="A1:D20 style range.")
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=READ_PAGE_ROWS, ge=1, le=READ_PAGE_ROWS)

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return clean_input(data, ("sheet", "cell_range"), ("offset", "limit"))


class WriteCellsArgs(BaseModel):
    """Write rows into a sheet from a start cell. Python asks the owner first."""

    path: str
    sheet: str
    start_cell: str = Field(description="Top-left cell, e.g. B2.")
    rows: list[list[str]] = Field(min_length=1)


class AddSheetArgs(BaseModel):
    """Add an empty sheet to a .xlsx file. Python asks the owner first."""

    path: str
    name: str


class ExportPdfArgs(BaseModel):
    """Write a PDF next to a .docx, .xlsx, .csv, .md or .txt file."""

    path: str
    paper: PAPER = "A4"

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return clean_input(data, (), ("paper",))
