"""Clean model tool input: strict schemas make weak models fill every field.

A model that must send every optional field sends empty values (`""`, `[]`,
`"null"`). These helpers turn them back into "not given" before validation, and
build a non-strict function spec where only the real required fields are required.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel

EMPTY_TEXTS = frozenset({"", "[]", "{}", "null", "none"})


def is_blank(value: Any) -> bool:
    """True for None, empty containers and the strings weak models send for them."""
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip().lower() in EMPTY_TEXTS
    return isinstance(value, list | dict) and not value


def clean_input(
    data: Any, optional: tuple[str, ...], dropped: tuple[str, ...] = ()
) -> Any:
    """Blank `optional` fields become None; blank `dropped` fields use their default.

    Anything that is not a dict is returned unchanged, so pydantic still reports it.
    """
    if not isinstance(data, dict):
        return data
    cleaned = dict(data)
    for name in optional:
        if name in cleaned and is_blank(cleaned[name]):
            cleaned[name] = None
    for name in dropped:
        if name in cleaned and (is_blank(cleaned[name]) or cleaned[name] == 0):
            del cleaned[name]
    return cleaned


def lenient_tool(model: type[BaseModel], name: str, description: str) -> dict[str, Any]:
    """A function spec without `strict`: optional fields stay optional."""
    return {
        "type": "function",
        "function": {
            "name": name,
            "description": description,
            "parameters": model.model_json_schema(),
        },
    }
