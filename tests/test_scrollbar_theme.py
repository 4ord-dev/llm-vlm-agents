"""The horizontal scroll bar looks like the vertical one."""

from __future__ import annotations

import re

from PySide6.QtWidgets import QApplication

from agent_project.gui.code_editor import CodeEditor
from agent_project.gui.theme import TOKENS, build_qss

_BLOCK = re.compile(r"(QScrollBar[^{]*)\{([^}]*)\}")
_BOX_WIDTH = 120
_BOX_HEIGHT = 80
_LONG_LINE = "x" * 400


def _rules() -> dict[str, dict[str, str]]:
    """Selector to {property: value}, for every QScrollBar rule of the sheet."""
    rules: dict[str, dict[str, str]] = {}
    for selector, body in _BLOCK.findall(build_qss(TOKENS)):
        pairs = [item.split(":", 1) for item in body.split(";") if ":" in item]
        rules[" ".join(selector.split())] = {k.strip(): v.strip() for k, v in pairs}
    return rules


def _mirror(properties: dict[str, str]) -> dict[str, str]:
    """The vertical rule turned on its side: height and width swap names."""
    swap = {"width": "height", "height": "width", "min-height": "min-width"}
    return {swap.get(key, key): value for key, value in properties.items()}


def test_every_vertical_rule_has_a_matching_horizontal_one() -> None:
    rules = _rules()
    vertical = {key: value for key, value in rules.items() if "vertical" in key}
    assert vertical
    for selector, properties in vertical.items():
        twin = selector.replace("vertical", "horizontal")
        assert rules.get(twin) == _mirror(properties), twin


def test_no_arrow_buttons_are_added() -> None:
    rules = _rules()
    twin = rules["QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal"]
    assert twin == {"width": "0"}
    assert not any("arrow" in selector for selector in rules)


def test_a_code_box_with_a_horizontal_bar_takes_the_global_sheet(qapp) -> None:
    app = QApplication.instance()
    previous = app.styleSheet()
    app.setStyleSheet(build_qss(TOKENS))
    box = CodeEditor()
    try:
        box.resize(_BOX_WIDTH, _BOX_HEIGHT)
        box.load(_LONG_LINE)
        box.show()
        QApplication.processEvents()
        bar = box.horizontalScrollBar()
        assert bar.maximum() > 0
        assert bar.height() == TOKENS.spacing.sm + 2
    finally:
        app.setStyleSheet(previous)
        box.close()
