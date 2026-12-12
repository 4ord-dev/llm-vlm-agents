"""Structured tool observations. Host paths stay out of the payload."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from agent_project.consts import STATUS_OK


@dataclass(frozen=True)
class ToolObservation:
    """Text the model sees. Host paths stay off this text."""

    text: str
    virtual_path: str | None = None
    image_host_path: Path | None = None
    image_fields: tuple[str, ...] = ()
    status: str = STATUS_OK
    confirm_subject: str | None = None
    sources: tuple[str, ...] = ()
    model_calls: tuple[dict[str, Any], ...] = ()
    auto_policy: str | None = None
    owner_note: str = ""


def observation(
    status: str,
    message: str,
    *,
    virtual_path: str | None = None,
    confirm_subject: str | None = None,
    sources: tuple[str, ...] = (),
    model_calls: tuple[dict[str, Any], ...] = (),
    auto_policy: str | None = None,
    owner_note: str = "",
    **fields: Any,
) -> ToolObservation:
    """JSON the model sees: status plus a short message."""
    payload: dict[str, Any] = {"status": status, "message": message}
    if virtual_path is not None:
        payload["path"] = virtual_path
    payload.update(fields)
    return ToolObservation(
        text=json.dumps(payload, ensure_ascii=False),
        virtual_path=virtual_path,
        status=status,
        confirm_subject=confirm_subject,
        sources=sources,
        model_calls=model_calls,
        auto_policy=auto_policy,
        owner_note=owner_note,
    )
