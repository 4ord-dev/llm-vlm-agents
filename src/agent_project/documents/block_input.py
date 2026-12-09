"""Accept the block shapes weak models actually send, and say what was expected."""

from __future__ import annotations

import json
from typing import Any

VALUE_KEYS = ("value", "content", "body")
BLOCK_KEYS = frozenset(
    {"type", "text", "level", "bold", "italic", "items", "rows", "path"}
)
TEXT_TYPES = frozenset({"heading", "paragraph"})
LIST_TYPES = frozenset({"bullets", "numbered"})
SHAPES = {
    "heading": '{"type": "heading", "text": "Title", "level": 1}',
    "paragraph": '{"type": "paragraph", "text": "Words."}',
    "bullets": '{"type": "bullets", "items": ["one", "two"]}',
    "numbered": '{"type": "numbered", "items": ["one", "two"]}',
    "table": '{"type": "table", "rows": [["Name", "Qty"], ["Bolt", "4"]]}',
    "image": '{"type": "image", "path": "/data/pic.png"}',
    "page_break": '{"type": "page_break"}',
}
FIELD_FOR = {
    "heading": "text",
    "paragraph": "text",
    "bullets": "items",
    "numbered": "items",
    "table": "rows",
}
UNKNOWN_KEYS = "Unknown block key(s) {keys}. A {kind} block looks like {shape}."
MISSING_FIELD = 'A {kind} block needs "{field}". It looks like {shape}.'


def _cell(value: Any) -> str:
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        inner = next((value[key] for key in ("text", "value") if key in value), None)
        return (
            _cell(inner) if inner is not None else json.dumps(value, ensure_ascii=False)
        )
    if value is None:
        return ""
    return str(value)


def _text(value: Any) -> str:
    if isinstance(value, list):
        return "\n".join(_cell(item) for item in value)
    return _cell(value)


def _items(value: Any) -> list[str]:
    if isinstance(value, str):
        return [line for line in value.splitlines() if line.strip()]
    if isinstance(value, list):
        return [_cell(item) for item in value]
    return [_cell(value)]


def _rows(value: Any) -> list[list[str]]:
    if isinstance(value, dict) and "rows" in value:
        value = value["rows"]
    if not isinstance(value, list):
        return [[_cell(value)]]
    return [
        [_cell(cell) for cell in row] if isinstance(row, list) else [_cell(row)]
        for row in value
    ]


_CONVERT = {"text": _text, "items": _items, "rows": _rows}


def normalise_block(data: Any) -> Any:
    """Map value/content/body to the right field and stringify cells.

    Anything that is not a block dict is returned unchanged, so pydantic reports it.
    Raises ValueError with the expected shape when the block cannot be understood.
    """
    if not isinstance(data, dict):
        return data
    kind = str(data.get("type", ""))
    unknown = sorted(set(data) - BLOCK_KEYS - set(VALUE_KEYS))
    shape = SHAPES.get(kind, SHAPES["paragraph"])
    if unknown:
        raise ValueError(
            UNKNOWN_KEYS.format(keys=", ".join(unknown), kind=kind, shape=shape)
        )
    block = {key: value for key, value in data.items() if key not in VALUE_KEYS}
    field = FIELD_FOR.get(kind)
    if field is None:
        return block
    given = next((data[key] for key in VALUE_KEYS if data.get(key) is not None), None)
    if block.get(field) is None and given is not None:
        block[field] = given
    if block.get(field) is None:
        raise ValueError(MISSING_FIELD.format(kind=kind, field=field, shape=shape))
    block[field] = _CONVERT[field](block[field])
    return block
