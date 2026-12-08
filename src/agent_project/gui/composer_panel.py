"""Floating glass composer: thumbnails, input, plus, mic and a round send/stop."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout

from agent_project.consts import (
    GUI_ATTACH_FILE_ACTION,
    GUI_ATTACH_PASTE_ACTION,
    GUI_COMPOSER_MAX_FRACTION,
    GUI_PROMPT_PLACEHOLDER,
    GUI_SEND_LABEL,
    GUI_STOP_LABEL,
)
from agent_project.gui.animated_button import AnimatedButton
from agent_project.gui.attach_bar import AttachStrip
from agent_project.gui.composer import Composer
from agent_project.gui.icons import set_button_icon
from agent_project.gui.motion import press
from agent_project.gui.panels import GlassPanel
from agent_project.gui.popups import GlassMenu
from agent_project.gui.theme import TOKENS


class ComposerPanel(GlassPanel):
    """Owns the layout only. The window wires send, attach and voice."""

    attach_file = Signal()
    paste_image = Signal()
    send_or_stop = Signal()

    def __init__(self, mic_button: QPushButton) -> None:
        super().__init__(
            TOKENS.radii.composer, shadow_px=TOKENS.layout.shadow_blur, strong=True
        )
        self.setAcceptDrops(False)
        self.chips = AttachStrip()
        self.prompt = Composer()
        self.prompt.setObjectName("composer-input")
        self.prompt.setPlaceholderText(GUI_PROMPT_PLACEHOLDER)
        self.plus = AnimatedButton()
        set_button_icon(self.plus, "plus")
        self.plus.setObjectName("composer-button")
        self.plus.setToolTip(GUI_ATTACH_FILE_ACTION)
        self.plus.setAccessibleName(GUI_ATTACH_FILE_ACTION)
        self._plus_menu = GlassMenu(self)
        self._plus_menu.addAction(GUI_ATTACH_FILE_ACTION, self.attach_file.emit)
        self._plus_menu.addAction(GUI_ATTACH_PASTE_ACTION, self.paste_image.emit)
        self.plus.setMenu(self._plus_menu)
        mic_button.setObjectName("composer-button")
        self.mic = mic_button
        self.send_button = QPushButton()
        self.send_button.setObjectName("send")
        self.send_button.clicked.connect(self.send_or_stop)
        for button in (self.plus, self.mic, self.send_button):
            size = TOKENS.layout.composer_button
            button.setFixedSize(size, size)
        self.set_busy(False)
        margin = TOKENS.spacing.md
        outer = QVBoxLayout(self)
        outer.setSpacing(TOKENS.spacing.sm)
        shadow = TOKENS.layout.shadow_blur
        outer.setContentsMargins(
            shadow + margin, shadow + margin, shadow + margin, shadow + margin
        )
        row = QHBoxLayout()
        row.setSpacing(TOKENS.spacing.xs)
        row.addWidget(self.plus, 0, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self.prompt, 1)
        row.addWidget(self.mic, 0, Qt.AlignmentFlag.AlignBottom)
        row.addWidget(self.send_button, 0, Qt.AlignmentFlag.AlignBottom)
        outer.addWidget(self.chips)
        outer.addLayout(row)

    def set_busy(self, busy: bool) -> None:
        if busy != bool(self.send_button.property("busy")):
            press(self.send_button)
        self.prompt.setEnabled(not busy)
        label = GUI_STOP_LABEL if busy else GUI_SEND_LABEL
        set_button_icon(self.send_button, "stop" if busy else "send", TOKENS.bg_bottom)
        self.send_button.setToolTip(label)
        self.send_button.setAccessibleName(label)
        self.send_button.setProperty("busy", busy)
        style = self.send_button.style()
        style.unpolish(self.send_button)
        style.polish(self.send_button)

    def fit_to(self, content_height: int) -> None:
        """Let the whole panel grow to a fraction of the chat column's height."""
        chrome = self.sizeHint().height() - self.prompt.height()
        room = round(content_height * GUI_COMPOSER_MAX_FRACTION) - chrome
        self.prompt.set_max_height(room)
