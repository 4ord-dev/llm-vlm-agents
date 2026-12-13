"""Where the blocks of a markdown text sit, and which of them a change touched.

A block is a paragraph, a list item or a code line as Qt lays it out. The plan
says, for each new block, how far it moved and whether its text is new, and
which old blocks went away.
"""

from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher

from PySide6.QtGui import QFont, QTextDocument

_EQUAL = "equal"
_DELETE = "delete"


@dataclass(frozen=True)
class Block:
    """One laid-out block: its top and height in the text, and its words."""

    top: int
    height: int
    text: str


@dataclass(frozen=True)
class PlacedBlock:
    """A block of the new text. `dy` is how far above it used to be."""

    block: Block
    dy: int
    fresh: bool


@dataclass(frozen=True)
class BlockPlan:
    """Everything the overlay needs to play one markdown change."""

    placed: list[PlacedBlock]
    removed: list[Block]

    def changed(self) -> bool:
        return bool(self.removed) or any(item.fresh for item in self.placed)


def lay_out(text: str, font: QFont, width: int) -> list[Block]:
    """The blocks of `text` set at `width` in `font`, as a label would set them."""
    document = QTextDocument()
    document.setDefaultFont(font)
    document.setTextWidth(width)
    document.setMarkdown(text)
    layout = document.documentLayout()
    blocks: list[Block] = []
    block = document.begin()
    while block.isValid():
        rect = layout.blockBoundingRect(block)
        blocks.append(Block(round(rect.top()), round(rect.height()), block.text()))
        block = block.next()
    return blocks


def plan_change(old: list[Block], new: list[Block]) -> BlockPlan:
    """Match blocks by their words. The rest is new text or text that left."""
    matcher = SequenceMatcher(
        None, [item.text for item in old], [item.text for item in new], autojunk=False
    )
    placed: list[PlacedBlock] = []
    removed: list[Block] = []
    carried = 0
    for tag, old_start, old_end, new_start, new_end in matcher.get_opcodes():
        if tag == _EQUAL:
            for before, after in zip(
                old[old_start:old_end], new[new_start:new_end], strict=True
            ):
                carried = before.top - after.top
                placed.append(PlacedBlock(after, carried, False))
            continue
        removed.extend(old[old_start:old_end])
        if tag == _DELETE:
            continue
        placed.extend(
            PlacedBlock(item, carried, True) for item in new[new_start:new_end]
        )
    return BlockPlan(placed, removed)
