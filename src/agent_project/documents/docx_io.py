"""Build, read and edit .docx files with python-docx. No store or gate here."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from docx import Document
from docx.document import Document as DocxDocument
from docx.oxml.ns import qn
from docx.shared import Inches
from docx.table import Table
from docx.text.paragraph import Paragraph

from agent_project.documents.constants import (
    BAD_BLOCK,
    BAD_IMAGE,
    BLOCK_BULLET_ITEM,
    BLOCK_BULLETS,
    BLOCK_HEADING,
    BLOCK_IMAGE,
    BLOCK_NUMBER_ITEM,
    BLOCK_NUMBERED,
    BLOCK_PAGE_BREAK,
    BLOCK_PARAGRAPH,
    BLOCK_TABLE,
    BULLET_STYLE,
    DRAWING_TAG,
    HEADING_STYLE_PREFIX,
    IMAGE_WIDTH_IN,
    MARKDOWN_HEADING,
    NEEDS,
    NO_HEADING,
    NO_LIMIT,
    NO_PARAGRAPH,
    NOTHING_FOUND,
    NUMBER_STYLE,
    OP_APPEND,
    OP_DELETE,
    OP_INSERT_AFTER,
    OP_REPLACE,
    PAGE_BREAK_ATTR,
    PAGE_BREAK_TYPE,
    TABLE_STYLE,
    TITLE_HEADING_LEVEL,
)
from agent_project.documents.tool_args import Block, EditOp


class DocumentError(ValueError):
    """The request cannot be applied; the message is for the model."""


ImagePath = Callable[[str], Path | None]


def _need(index: int, block: Block, what: str) -> DocumentError:
    return DocumentError(BAD_BLOCK.format(index=index, kind=block.type, need=what))


def _add_table(document: DocxDocument, rows: list[list[str]]) -> None:
    width = max(len(row) for row in rows)
    table = document.add_table(rows=len(rows), cols=width)
    table.style = TABLE_STYLE
    for row_index, row in enumerate(rows):
        for column, text in enumerate(row):
            cell = table.cell(row_index, column)
            cell.text = text
            if row_index == 0:
                for run in cell.paragraphs[0].runs:
                    run.bold = True


def add_block(
    document: DocxDocument, block: Block, index: int, image_path: ImagePath
) -> None:
    """Append one block at the end of the document."""
    kind = block.type
    if kind == BLOCK_HEADING:
        if not block.text:
            raise _need(index, block, "text")
        document.add_heading(block.text, block.level)
    elif kind == BLOCK_PARAGRAPH:
        if block.text is None:
            raise _need(index, block, "text")
        run = document.add_paragraph().add_run(block.text)
        run.bold = block.bold or None
        run.italic = block.italic or None
    elif kind in (BLOCK_BULLETS, BLOCK_NUMBERED):
        if not block.items:
            raise _need(index, block, "items")
        style = BULLET_STYLE if kind == BLOCK_BULLETS else NUMBER_STYLE
        for item in block.items:
            document.add_paragraph(item, style=style)
    elif kind == BLOCK_TABLE:
        if not block.rows or not any(block.rows):
            raise _need(index, block, "rows")
        _add_table(document, block.rows)
    elif kind == BLOCK_PAGE_BREAK:
        document.add_page_break()
    elif kind == BLOCK_IMAGE:
        host = image_path(block.path or "")
        if host is None:
            raise DocumentError(BAD_IMAGE.format(path=block.path))
        document.add_picture(str(host), width=Inches(IMAGE_WIDTH_IN))


def create_docx(
    path: Path, title: str | None, blocks: list[Block], image_path: ImagePath
) -> None:
    """Write a new document; validation errors leave no file behind."""
    document = Document()
    if title:
        document.add_heading(title, TITLE_HEADING_LEVEL)
    for index, block in enumerate(blocks):
        add_block(document, block, index, image_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    document.save(str(path))


def _body_items(document: DocxDocument) -> list[Paragraph | Table]:
    """Paragraphs and tables in document order; the index used by the tools."""
    items: list[Paragraph | Table] = []
    for child in document.element.body.iterchildren():
        if child.tag == qn("w:p"):
            items.append(Paragraph(child, document))
        elif child.tag == qn("w:tbl"):
            items.append(Table(child, document))
    return items


def _heading_level(paragraph: Paragraph) -> int | None:
    name = paragraph.style.name if paragraph.style is not None else ""
    if name == "Title":
        return TITLE_HEADING_LEVEL + 1
    if not name.startswith(HEADING_STYLE_PREFIX):
        return None
    tail = name[len(HEADING_STYLE_PREFIX) :]
    return int(tail) if tail.isdigit() else 1


def _paragraph_block(index: int, paragraph: Paragraph) -> dict[str, Any]:
    element = paragraph._p
    if any(
        brk.get(qn("w:type")) == PAGE_BREAK_TYPE
        for brk in element.iter(qn(PAGE_BREAK_ATTR))
    ):
        return {"index": index, "type": BLOCK_PAGE_BREAK}
    if next(element.iter(qn(DRAWING_TAG)), None) is not None:
        return {"index": index, "type": BLOCK_IMAGE}
    level = _heading_level(paragraph)
    if level is not None:
        return {
            "index": index,
            "type": BLOCK_HEADING,
            "level": level,
            "text": paragraph.text,
        }
    name = paragraph.style.name if paragraph.style is not None else ""
    kind = BLOCK_PARAGRAPH
    if name == BULLET_STYLE:
        kind = BLOCK_BULLET_ITEM
    elif name == NUMBER_STYLE:
        kind = BLOCK_NUMBER_ITEM
    return {"index": index, "type": kind, "text": paragraph.text}


def read_blocks(path: Path) -> list[dict[str, Any]]:
    """Every block of the document, in order, with the index edit ops use."""
    document = Document(str(path))
    blocks: list[dict[str, Any]] = []
    for index, item in enumerate(_body_items(document)):
        if isinstance(item, Table):
            rows = [[cell.text for cell in row.cells] for row in item.rows]
            blocks.append({"index": index, "type": BLOCK_TABLE, "rows": rows})
            continue
        blocks.append(_paragraph_block(index, item))
    return blocks


def blocks_to_markdown(blocks: list[dict[str, Any]]) -> str:
    """Markdown for the PDF export; lists and tables survive, styling does not."""
    lines: list[str] = []
    for block in blocks:
        kind = block["type"]
        if kind == BLOCK_HEADING:
            lines.append(f"{MARKDOWN_HEADING * block['level']} {block['text']}")
        elif kind == BLOCK_BULLET_ITEM:
            lines.append(f"- {block['text']}")
        elif kind == BLOCK_NUMBER_ITEM:
            lines.append(f"1. {block['text']}")
        elif kind == BLOCK_TABLE:
            lines.extend(_table_markdown(block["rows"]))
        elif kind == BLOCK_PARAGRAPH:
            lines.append(block["text"])
        lines.append("")
    return "\n".join(lines)


def _table_markdown(rows: list[list[str]]) -> list[str]:
    if not rows:
        return []
    width = len(rows[0])
    lines = ["| " + " | ".join(rows[0]) + " |", "|" + " --- |" * width]
    lines.extend("| " + " | ".join(row) + " |" for row in rows[1:])
    return lines


def _replace_in_paragraph(
    paragraph: Paragraph, find: str, replace: str, budget: int
) -> int:
    """Replace up to `budget` matches; formatting is kept when a match is in one run."""
    done = 0
    for run in paragraph.runs:
        while done < budget and find in run.text:
            run.text = run.text.replace(find, replace, 1)
            done += 1
    if done < budget and find in paragraph.text:
        text = paragraph.text
        while done < budget and find in text:
            text = text.replace(find, replace, 1)
            done += 1
        first, *rest = paragraph.runs
        first.text = text
        for run in rest:
            run.text = ""
    return done


def _all_paragraphs(document: DocxDocument) -> list[Paragraph]:
    paragraphs: list[Paragraph] = []
    for item in _body_items(document):
        if isinstance(item, Paragraph):
            paragraphs.append(item)
            continue
        for row in item.rows:
            for cell in row.cells:
                paragraphs.extend(cell.paragraphs)
    return paragraphs


def _replace_text(document: DocxDocument, operation: EditOp) -> int:
    if not operation.find:
        raise DocumentError(NEEDS.format(op=OP_REPLACE, need="find"))
    replace = operation.replace or ""
    budget = operation.count or NO_LIMIT
    total = 0
    for paragraph in _all_paragraphs(document):
        if total >= budget:
            break
        total += _replace_in_paragraph(
            paragraph, operation.find, replace, budget - total
        )
    return total


def _insert_after(
    document: DocxDocument, operation: EditOp, image_path: ImagePath
) -> None:
    if not operation.heading or operation.block is None:
        need = "heading and block"
        raise DocumentError(NEEDS.format(op=OP_INSERT_AFTER, need=need))
    wanted = operation.heading.strip().casefold()
    anchor = next(
        (
            item
            for item in _body_items(document)
            if isinstance(item, Paragraph)
            and _heading_level(item) is not None
            and item.text.strip().casefold() == wanted
        ),
        None,
    )
    if anchor is None:
        raise DocumentError(NO_HEADING.format(heading=operation.heading))
    before = set(document.element.body.iterchildren())
    add_block(document, operation.block, 0, image_path)
    added = [c for c in document.element.body.iterchildren() if c not in before]
    cursor = anchor._p
    for element in added:
        cursor.addnext(element)
        cursor = element


def _delete(document: DocxDocument, operation: EditOp) -> None:
    items = _body_items(document)
    index = operation.index
    if index is None or index >= len(items):
        raise DocumentError(NO_PARAGRAPH.format(index=index))
    element = items[index]._element
    element.getparent().remove(element)


def edit_docx(path: Path, ops: list[EditOp], image_path: ImagePath) -> str:
    """Apply the ops in order and save once. Returns a short summary."""
    document = Document(str(path))
    replaced = 0
    notes: list[str] = []
    for operation in ops:
        if operation.op == OP_APPEND and operation.block is not None:
            add_block(document, operation.block, 0, image_path)
            notes.append("appended")
        elif operation.op == OP_REPLACE:
            count = _replace_text(document, operation)
            replaced += count
            notes.append(f"{count} replaced")
        elif operation.op == OP_INSERT_AFTER:
            _insert_after(document, operation, image_path)
            notes.append("inserted")
        elif operation.op == OP_DELETE:
            _delete(document, operation)
            notes.append("deleted")
        else:
            raise DocumentError(NEEDS.format(op=operation.op, need="its arguments"))
    if replaced == 0 and all(op.op == OP_REPLACE for op in ops):
        raise DocumentError(NOTHING_FOUND)
    document.save(str(path))
    return ", ".join(notes)
