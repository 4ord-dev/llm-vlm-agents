"""Long input wraps; there is never a horizontal scrollbar."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from agent_project.gui.composer import Composer

WIDTHS = (400, 700, 1100)
UNBROKEN = "x" * 300
WORDS = " ".join(f"word{index}" for index in range(40))


@pytest.mark.parametrize("width", WIDTHS)
@pytest.mark.parametrize("text", [UNBROKEN, WORDS], ids=["unbroken", "words"])
def test_text_wraps_without_a_horizontal_scrollbar(qapp, width, text) -> None:
    composer = Composer()
    composer.setFixedWidth(width)
    composer.show()
    composer.setPlainText(text)
    QApplication.processEvents()
    bar = composer.horizontalScrollBar()
    assert composer.horizontalScrollBarPolicy() == Qt.ScrollBarPolicy.ScrollBarAlwaysOff
    assert bar.maximum() == 0 and not bar.isVisible()
    assert composer.document().documentLayout().documentSize().height() > 1
    composer.close()
