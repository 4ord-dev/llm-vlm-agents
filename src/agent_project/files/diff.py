"""What changed between two versions of a text. Pure: no Qt, no files.

Lines are compared first. Inside a block of changed lines the words are
compared, so a single edited word is not a whole replaced line.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from difflib import SequenceMatcher

KIND_DELETE = "delete"
KIND_REPLACE = "replace"
KIND_INSERT = "insert"
KIND_LINE_REMOVE = "line_remove"
KIND_LINE_ADD = "line_add"
MAX_CHANGED_LINES = 200
_TOKEN = re.compile(r"\s+|\w+|[^\w\s]")
_LINE = re.compile(r"[^\n]*\n|[^\n]+")
_NEWLINE = "\n"
_OP_DELETE = "delete"
_OP_INSERT = "insert"
_OP_REPLACE = "replace"
_OP_EQUAL = "equal"


@dataclass(frozen=True)
class DiffSpan:
    """A change as character offsets: `[old_start, old_end)` becomes the new range."""

    kind: str
    old_start: int
    old_end: int
    new_start: int
    new_end: int


@dataclass(frozen=True)
class LineChange:
    """One changed line for a read-only list: removed from `old`, or added in `new`."""

    kind: str
    text: str


def diff_text(old: str, new: str) -> list[DiffSpan] | None:
    """Spans in text order, or None when more than `MAX_CHANGED_LINES` lines changed."""
    old_lines = _lines(old)
    new_lines = _lines(new)
    old_at = _offsets(old_lines)
    new_at = _offsets(new_lines)
    spans: list[DiffSpan] = []
    changed = 0
    matcher = SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == _OP_EQUAL:
            continue
        changed += max(i2 - i1, j2 - j1)
        if changed > MAX_CHANGED_LINES:
            return None
        block = (old_at[i1], old_at[i2], new_at[j1], new_at[j2])
        if tag == _OP_DELETE:
            spans.append(DiffSpan(KIND_LINE_REMOVE, *block))
        elif tag == _OP_INSERT:
            spans.append(DiffSpan(KIND_LINE_ADD, *block))
        else:
            spans.extend(
                _words(old[block[0] : block[1]], new[block[2] : block[3]], block)
            )
    return spans


def line_changes(old: str, new: str) -> list[LineChange]:
    """Removed and added lines, for showing what an outside write would change."""
    old_lines = [line.rstrip(_NEWLINE) for line in _lines(old)]
    new_lines = [line.rstrip(_NEWLINE) for line in _lines(new)]
    changes: list[LineChange] = []
    matcher = SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag == _OP_EQUAL:
            continue
        changes.extend(LineChange(KIND_LINE_REMOVE, line) for line in old_lines[i1:i2])
        changes.extend(LineChange(KIND_LINE_ADD, line) for line in new_lines[j1:j2])
    return changes


def _words(old: str, new: str, block: tuple[int, int, int, int]) -> list[DiffSpan]:
    """Word spans of one changed block; `block` holds its offsets in both texts."""
    old_base, new_base = block[0], block[2]
    old_tokens = _TOKEN.findall(old)
    new_tokens = _TOKEN.findall(new)
    old_at = _offsets(old_tokens)
    new_at = _offsets(new_tokens)
    kinds = {
        _OP_DELETE: KIND_DELETE,
        _OP_INSERT: KIND_INSERT,
        _OP_REPLACE: KIND_REPLACE,
    }
    matcher = SequenceMatcher(None, old_tokens, new_tokens, autojunk=False)
    return [
        DiffSpan(
            kinds[tag],
            old_base + old_at[i1],
            old_base + old_at[i2],
            new_base + new_at[j1],
            new_base + new_at[j2],
        )
        for tag, i1, i2, j1, j2 in matcher.get_opcodes()
        if tag != _OP_EQUAL
    ]


def _lines(text: str) -> list[str]:
    """Lines split on `\\n` only, each keeping its newline (the last may lack one)."""
    return _LINE.findall(text)


def _offsets(pieces: list[str]) -> list[int]:
    """Where each piece starts, plus the total length at the end."""
    offsets = [0]
    for piece in pieces:
        offsets.append(offsets[-1] + len(piece))
    return offsets
