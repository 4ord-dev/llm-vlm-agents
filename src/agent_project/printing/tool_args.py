"""Argument models of the print tools."""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, model_validator

from agent_project.printing.constants import COPIES_MAX, COPIES_MIN
from agent_project.tool_input import clean_input


class ListPrintersArgs(BaseModel):
    """List the printers (CUPS queues) of this computer."""


class PreparePrintArgs(BaseModel):
    """Render something to a PDF and a preview. Prints nothing."""

    source: str | None = Field(
        default=None,
        description=(
            "Virtual path of an image, PDF, text, markdown, CSV or XLSX file, "
            "such as /data/image.png."
        ),
    )
    text: str | None = Field(default=None, description="Inline text to print.")
    table: list[list[str]] | None = Field(
        default=None,
        description="Inline table: rows of cells; the first is the header.",
    )
    sheet: str | None = Field(default=None, description="XLSX sheet name.")
    cell_range: str | None = Field(default=None, description="XLSX range, e.g. A1:D20.")
    title: str = Field(default="Print", max_length=80)
    printer: str | None = Field(
        default=None, description="Queue name from list_printers; default if omitted."
    )
    copies: int = Field(default=COPIES_MIN, ge=COPIES_MIN, le=COPIES_MAX)
    paper: Literal["A4", "A3", "Letter"] = "A4"
    orientation: Literal["auto", "portrait", "landscape"] = "auto"
    color: Literal["auto", "color", "mono"] = "auto"
    fit: Literal["fit", "actual"] = "fit"

    @model_validator(mode="before")
    @classmethod
    def _blank_means_not_given(cls, data):
        return clean_input(
            data,
            ("source", "text", "table", "sheet", "cell_range", "printer"),
            ("paper", "orientation", "color", "fit", "copies", "title"),
        )


class PrintDocumentArgs(BaseModel):
    """Send a prepared document to the printer after the owner agrees."""

    print_id: str = Field(
        min_length=1, max_length=40, description="From prepare_print."
    )


class CancelPrintJobArgs(BaseModel):
    """Cancel one queued job this app sent."""

    job_id: str = Field(
        min_length=1, max_length=80, description="The job_id from print_document."
    )
