"""Live activity under a pending reply: one row per tool call."""

from __future__ import annotations

import json
from typing import Any

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QFrame, QLabel, QToolButton, QVBoxLayout

from agent_project.consts import (
    GUI_ANSWER_ROW,
    GUI_COLLAPSED_ARROW,
    GUI_PILL_ARROW,
    GUI_STEPS_ACTIVE_TITLE,
    GUI_STEPS_DONE_TITLE,
    GUI_STEPS_WORD,
    STATUS_OK,
)
from agent_project.gui.theme import TOKENS
from agent_project.policy import injection_text

_THUMB_NAME = "activity-thumb"

_SUMMARY_KEYS = ("path", "query", "command", "title", "name", "url")
_RUNNING = "…"
_DONE = "✓"
_FAILED = "✗"


def summarize_call(arguments: Any) -> str:
    """Short, virtual-path-only view of a tool call's arguments."""
    raw = arguments
    if isinstance(raw, str):
        try:
            raw = json.loads(raw or "{}")
        except json.JSONDecodeError:
            return ""
    if not isinstance(raw, dict):
        return ""
    for key in _SUMMARY_KEYS:
        if raw.get(key):
            return str(raw[key])
    return ""


def step_record(
    name: str, arguments: Any, observation: str, duration_s: float
) -> dict[str, Any]:
    """One saved step: name, short args, status, duration. No tool output."""
    args = summarize_call(arguments)
    if injection_text(args) is not None:
        args = ""
    return {
        "name": name,
        "args": args,
        "status": observation_status(observation),
        "duration_s": duration_s,
    }


def _row_text(name: str, args: str, status: str, duration_s: float) -> str:
    icon = _DONE if status == STATUS_OK else _FAILED
    detail = f" {args}" if args else ""
    spent = f"{duration_s:.0f}s"
    return f"{icon} {name}{detail} · {status} · {spent}"


def observation_status(observation: str) -> str:
    try:
        payload = json.loads(observation)
    except json.JSONDecodeError:
        return STATUS_OK
    if isinstance(payload, dict):
        return str(payload.get("status") or STATUS_OK)
    return STATUS_OK


class ActivityPanel(QFrame):
    """Header (step, elapsed) plus tool rows. Collapses when the run ends."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("activity")
        self._step = 0
        self._elapsed_s = 0.0
        self._finished = False
        self._rows: list[tuple[str, QLabel]] = []
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(2)
        self._header = QToolButton()
        self._header.setObjectName("activity-header")
        self._header.setCheckable(True)
        self._header.setChecked(True)
        self._header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        self._header.toggled.connect(self._toggle_rows)
        self._body = QFrame()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(2)
        layout.addWidget(self._header, 0, Qt.AlignmentFlag.AlignLeft)
        layout.addWidget(self._body)
        self.refresh(0.0)

    def refresh(self, elapsed_s: float, step: int | None = None) -> None:
        if self._finished:
            return
        if step is not None:
            self._step = step
        self._elapsed_s = elapsed_s
        self._header.setText(self._title(GUI_STEPS_ACTIVE_TITLE))

    def add_calls(self, names: list[str]) -> None:
        for name in names:
            label = QLabel(f"{_RUNNING} {name}")
            label.setObjectName("activity-row")
            self._rows.append((name, label))
            self._body_layout.addWidget(label)

    def finish_call(
        self,
        name: str,
        arguments: Any,
        observation: str,
        thumb: QPixmap | None = None,
    ) -> None:
        status = observation_status(observation)
        icon = _DONE if status == STATUS_OK else _FAILED
        text = f"{icon} {name} {summarize_call(arguments)} · {status}"
        for row_name, label in self._rows:
            if row_name == name and label.text().startswith(_RUNNING):
                label.setText(text)
                self._add_thumb(thumb)
                return
        label = QLabel(text)
        label.setObjectName("activity-row")
        self._rows.append((name, label))
        self._body_layout.addWidget(label)
        self._add_thumb(thumb)

    def _add_thumb(self, thumb: QPixmap | None) -> None:
        if thumb is None or thumb.isNull():
            return
        preview = QLabel()
        preview.setObjectName(_THUMB_NAME)
        side = TOKENS.layout.thumbnail
        preview.setPixmap(
            thumb.scaledToWidth(side, Qt.TransformationMode.SmoothTransformation)
        )
        self._body_layout.addWidget(preview)

    def finish(self, steps: int, elapsed_s: float, answered: bool = False) -> None:
        """End the run; the model call that wrote the answer gets its own row."""
        if answered:
            label = QLabel(f"{_DONE} {GUI_ANSWER_ROW} · {STATUS_OK}")
            label.setObjectName("activity-row")
            self._rows.append((GUI_ANSWER_ROW, label))
            self._body_layout.addWidget(label)
        self._finished = True
        self._step = steps
        self._elapsed_s = elapsed_s
        self._header.setText(self._title(GUI_STEPS_DONE_TITLE))
        self._header.setChecked(False)

    def show_saved(self, rows: list[dict], steps: int, elapsed_s: float) -> None:
        """A finished run loaded from the chat store. No row means no header."""
        for row in rows:
            if not isinstance(row, dict):
                continue
            text = _row_text(
                str(row.get("name") or ""),
                str(row.get("args") or ""),
                str(row.get("status") or STATUS_OK),
                float(row.get("duration_s") or 0),
            )
            label = QLabel(text)
            label.setObjectName("activity-row")
            self._rows.append((str(row.get("name") or ""), label))
            self._body_layout.addWidget(label)
        self._finished = True
        self._step = steps
        self._elapsed_s = elapsed_s
        self._header.setChecked(False)
        self._header.setText(self._title(GUI_STEPS_DONE_TITLE))

    def rows_visible(self) -> bool:
        return not self._body.isHidden()

    def row_texts(self) -> list[str]:
        return [label.text() for _name, label in self._rows]

    def _toggle_rows(self, expanded: bool) -> None:
        self._body.setVisible(expanded)

    def _title(self, prefix: str) -> str:
        arrow = GUI_PILL_ARROW if self._header.isChecked() else GUI_COLLAPSED_ARROW
        noun = GUI_STEPS_WORD if self._step == 1 else GUI_STEPS_WORD + "s"
        steps = f" · {self._step} {noun}" if self._step else ""
        return f"{prefix}{steps} · {self._elapsed_s:.0f}s {arrow}"
