"""Settings box: which tools our MCP server exposes, as grouped checkboxes."""

from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from agent_project.gui.form_helpers import HintLabel
from agent_project.gui.theme import TOKENS
from agent_project.mcp_tools import (
    ALL_TOOL_NAMES,
    GROUPS,
    MCP_TOOLS,
    read_only_names,
    resolve_exposed,
)

EXPOSED_TITLE = "Exposed tools (our MCP server)"
EXPOSED_HINT = (
    "Only checked tools are listed to MCP clients. Changes apply when the desk "
    "MCP server restarts; it restarts on Save while it is on."
)


class ExposedToolsBox(QWidget):
    """Checkbox list with the Read-only, Select all and Select none presets."""

    def __init__(self, stored: list[str] | None) -> None:
        super().__init__()
        self._boxes: dict[str, QCheckBox] = {}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(TOKENS.spacing.sm)
        title = QLabel(EXPOSED_TITLE)
        title.setObjectName("section-title")
        layout.addWidget(title)
        layout.addWidget(HintLabel(EXPOSED_HINT))
        presets = QHBoxLayout()
        for label, names in (
            ("Read-only only", read_only_names()),
            ("Select all", ALL_TOOL_NAMES),
            ("Select none", frozenset()),
        ):
            button = QPushButton(label)
            button.clicked.connect(
                lambda _=False, chosen=names: self.set_selected(chosen)
            )
            presets.addWidget(button)
        presets.addStretch(1)
        layout.addLayout(presets)
        for group in GROUPS:
            heading = QLabel(group)
            heading.setObjectName("hint")
            layout.addWidget(heading)
            for tool in (item for item in MCP_TOOLS if item.group == group):
                box = QCheckBox(tool.name)
                self._boxes[tool.name] = box
                layout.addWidget(box)
        self.set_selected(resolve_exposed(stored))

    def set_selected(self, names: frozenset[str]) -> None:
        """Tick exactly these tools."""
        for name, box in self._boxes.items():
            box.setChecked(name in names)

    def selected(self) -> list[str]:
        """The ticked tools, sorted."""
        return sorted(name for name, box in self._boxes.items() if box.isChecked())
