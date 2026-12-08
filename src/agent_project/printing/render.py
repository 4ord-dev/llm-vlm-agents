"""Turn images, text, markdown and tables into a PDF plus a PNG preview of page 1.

Only Qt is used (QPdfWriter and QTextDocument): no new dependency. Fidelity is
simple on purpose, and the preview is what the owner approves.
"""

from __future__ import annotations

import html
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QMarginsF, QRect, QRectF, QSizeF, Qt
from PySide6.QtGui import (
    QFont,
    QGuiApplication,
    QImage,
    QPageLayout,
    QPageSize,
    QPainter,
    QPdfWriter,
    QTextDocument,
)

from agent_project.printing.constants import (
    BODY_FONT_PT,
    COMMAND_TIMEOUT_S,
    PAGE_MARGIN_MM,
    PAPER_A3,
    PAPER_A4,
    PAPER_LETTER,
    PDF_PAGE_PATTERN,
    PREVIEW_DPI,
    RENDER_DPI,
    TABLE_FONT_PT,
    TEXT_FONT,
)

_PAGE_IDS = {
    PAPER_A4: QPageSize.PageSizeId.A4,
    PAPER_A3: QPageSize.PageSizeId.A3,
    PAPER_LETTER: QPageSize.PageSizeId.Letter,
}
_WIDE_TABLE_COLUMNS = 6
_APP: list[QGuiApplication] = []


class RenderError(ValueError):
    """The source cannot be rendered; the message is for the model."""


@dataclass(frozen=True)
class Rendered:
    """A finished PDF, an optional preview PNG and the page count."""

    pdf_path: Path
    preview_path: Path | None
    pages: int


def ensure_gui_app() -> None:
    """Fonts and images need a QGuiApplication; make one when none exists."""
    if QGuiApplication.instance() is None:
        _APP.append(QGuiApplication(["agentic-print"]))


def _layout(paper: str, landscape: bool) -> QPageLayout:
    margins = QMarginsF(PAGE_MARGIN_MM, PAGE_MARGIN_MM, PAGE_MARGIN_MM, PAGE_MARGIN_MM)
    orientation = (
        QPageLayout.Orientation.Landscape
        if landscape
        else QPageLayout.Orientation.Portrait
    )
    return QPageLayout(
        QPageSize(_PAGE_IDS[paper]), orientation, margins, QPageLayout.Unit.Millimeter
    )


def _writer(pdf_path: Path, layout: QPageLayout) -> QPdfWriter:
    writer = QPdfWriter(str(pdf_path))
    writer.setPageLayout(layout)
    writer.setResolution(RENDER_DPI)
    return writer


def _preview_image(layout: QPageLayout) -> tuple[QImage, QRect]:
    """A white page at preview resolution and its printable rectangle."""
    size = layout.fullRect(QPageLayout.Unit.Inch)
    full = QRect(
        0, 0, round(size.width() * PREVIEW_DPI), round(size.height() * PREVIEW_DPI)
    )
    image = QImage(full.size(), QImage.Format.Format_RGB32)
    image.fill(Qt.GlobalColor.white)
    inch = layout.margins(QPageLayout.Unit.Inch)
    printable = QRect(
        round(inch.left() * PREVIEW_DPI),
        round(inch.top() * PREVIEW_DPI),
        full.width() - round((inch.left() + inch.right()) * PREVIEW_DPI),
        full.height() - round((inch.top() + inch.bottom()) * PREVIEW_DPI),
    )
    return image, printable


def _paint_image(painter: QPainter, area: QRect, image: QImage, fit: bool) -> None:
    size = image.size().scaled(area.size(), Qt.AspectRatioMode.KeepAspectRatio)
    if not fit:
        size = image.size().boundedTo(area.size())
    target = QRect(0, 0, size.width(), size.height())
    target.moveCenter(area.center())
    painter.drawImage(target, image)


def render_image(
    source: Path,
    pdf_path: Path,
    preview_path: Path,
    paper: str,
    orientation: str,
    fit: str,
) -> Rendered:
    """One page holding the image, fit to the printable area."""
    ensure_gui_app()
    image = QImage(str(source))
    if image.isNull():
        raise RenderError("the image could not be read")
    landscape = orientation == "landscape" or (
        orientation == "auto" and image.width() > image.height()
    )
    layout = _layout(paper, landscape)
    writer = _writer(pdf_path, layout)
    painter = QPainter(writer)
    area = layout.paintRectPixels(RENDER_DPI)
    _paint_image(painter, QRect(0, 0, area.width(), area.height()), image, fit == "fit")
    painter.end()
    page, printable = _preview_image(layout)
    painter = QPainter(page)
    _paint_image(painter, printable, image, fit == "fit")
    painter.end()
    page.save(str(preview_path))
    return Rendered(pdf_path, preview_path, 1)


def _document_pdf(
    document: QTextDocument,
    pdf_path: Path,
    preview_path: Path,
    paper: str,
    landscape: bool,
) -> Rendered:
    layout = _layout(paper, landscape)
    writer = _writer(pdf_path, layout)
    document.print_(writer)
    pages = _pdf_pages(pdf_path)
    page, printable = _preview_image(layout)
    preview_doc = document.clone()
    preview_doc.setPageSize(QSizeF(printable.size()))
    painter = QPainter(page)
    painter.translate(printable.topLeft())
    preview_doc.drawContents(painter, QRectF(QRect(0, 0, *_size(printable))))
    painter.end()
    page.save(str(preview_path))
    return Rendered(pdf_path, preview_path, pages)


def _size(rect: QRect) -> tuple[int, int]:
    return rect.width(), rect.height()


def render_text(
    text: str,
    pdf_path: Path,
    preview_path: Path,
    paper: str,
    orientation: str,
    *,
    markdown: bool,
) -> Rendered:
    """Plain text in a monospace font, or markdown with its own styling."""
    ensure_gui_app()
    document = QTextDocument()
    if markdown:
        document.setDefaultFont(QFont(QGuiApplication.font().family(), BODY_FONT_PT))
        document.setMarkdown(text)
    else:
        document.setDefaultFont(QFont(TEXT_FONT, TABLE_FONT_PT))
        document.setPlainText(text)
    return _document_pdf(
        document, pdf_path, preview_path, paper, orientation == "landscape"
    )


def table_html(rows: list[list[str]]) -> str:
    """A bordered HTML table; the first row is the header."""
    lines = ['<table border="1" cellspacing="0" cellpadding="4" width="100%">']
    for index, row in enumerate(rows):
        tag = "th" if index == 0 else "td"
        cells = "".join(f"<{tag}>{html.escape(cell)}</{tag}>" for cell in row)
        lines.append(f"<tr>{cells}</tr>")
    lines.append("</table>")
    return "\n".join(lines)


def render_table(
    rows: list[list[str]],
    pdf_path: Path,
    preview_path: Path,
    paper: str,
    orientation: str,
) -> Rendered:
    """A table; wide ones go to a landscape page when the orientation is auto."""
    if not rows:
        raise RenderError("the table has no rows")
    ensure_gui_app()
    document = QTextDocument()
    document.setDefaultFont(QFont(QGuiApplication.font().family(), TABLE_FONT_PT))
    document.setHtml(table_html(rows))
    wide = max(len(row) for row in rows) > _WIDE_TABLE_COLUMNS
    landscape = orientation == "landscape" or (orientation == "auto" and wide)
    return _document_pdf(document, pdf_path, preview_path, paper, landscape)


def _pdf_pages(path: Path) -> int:
    return max(len(re.findall(PDF_PAGE_PATTERN, path.read_bytes())), 1)


def _sips_preview(pdf_path: Path, preview_path: Path) -> Path | None:
    """macOS can draw page 1 of a PDF; elsewhere there is no preview."""
    if sys.platform != "darwin" or not shutil.which("sips"):
        return None
    try:
        subprocess.run(
            ["sips", "-s", "format", "png", str(pdf_path), "--out", str(preview_path)],
            capture_output=True,
            timeout=COMMAND_TIMEOUT_S,
            check=True,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return preview_path if preview_path.is_file() else None


def render_pdf(source: Path, pdf_path: Path, preview_path: Path) -> Rendered:
    """A PDF is printed as it is."""
    shutil.copyfile(source, pdf_path)
    return Rendered(
        pdf_path, _sips_preview(pdf_path, preview_path), _pdf_pages(pdf_path)
    )


__all__ = [
    "RenderError",
    "Rendered",
    "render_image",
    "render_pdf",
    "render_table",
    "render_text",
    "table_html",
]
