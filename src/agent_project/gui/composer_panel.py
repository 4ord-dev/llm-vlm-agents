"""Floating glass composer: thumbnails, input, plus, mic and a round send/stop."""

from __future__ import annotations

from PySide6.QtCore import QEasingCurve, QEvent, QObject, Qt, Signal
from PySide6.QtGui import QColor, QMouseEvent, QPainter, QPaintEvent, QPen, QTextCursor
from PySide6.QtWidgets import QHBoxLayout, QPushButton, QVBoxLayout, QWidget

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
from agent_project.gui.mic_level import MicLevelOverlay
from agent_project.gui.motion import animate, hover_fade, hover_level
from agent_project.gui.panels import GlassPanel
from agent_project.gui.popups import GlassMenu
from agent_project.gui.pulse_overlay import PulseOverlay
from agent_project.gui.send_button import SendButton
from agent_project.gui.theme import TOKENS, qt_color

HALF_PIXEL = 0.5


class ComposerPanel(GlassPanel):
    """Owns the layout only. The window wires send, attach and voice."""

    attach_file = Signal()
    paste_image = Signal()
    send_or_stop = Signal()

    def set_backdrop(self, backdrop) -> None:
        """A heavier blur and tint than the pills, so typed text stays readable."""
        glass = TOKENS.glass
        super().set_backdrop(
            backdrop,
            glass.composer_backdrop_downscale,
            glass.composer_backdrop_passes,
            glass.composer_tint,
            (
                glass.composer_focus_backdrop_downscale,
                glass.composer_focus_backdrop_passes,
                glass.composer_focus_tint,
            ),
        )

    def __init__(
        self, mic_button: QPushButton, voice_status: QWidget | None = None
    ) -> None:
        super().__init__(
            TOKENS.radii.composer, shadow_px=TOKENS.layout.shadow_blur, strong=True
        )
        self.setAcceptDrops(False)
        hover_fade(self)
        self._focus_level = 0.0
        self._press_level = 0.0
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
        self.send_button = SendButton()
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
        self.prompt.installEventFilter(self)
        self.chips.installEventFilter(self)
        self.pulse = PulseOverlay(self.send_button, self)
        self.mic_level = MicLevelOverlay(self.mic, self)
        if voice_status is not None:
            outer.insertWidget(0, voice_status)
        self.prompt.setAttribute(Qt.WidgetAttribute.WA_Hover, False)
        self.prompt.setAttribute(Qt.WidgetAttribute.WA_MacShowFocusRect, False)
        for button in (self.plus, self.mic, self.send_button):
            button.setFocusPolicy(Qt.FocusPolicy.TabFocus)

    def focus_level(self) -> float:
        return self._focus_level

    def focus_ring_level(self) -> float:
        """0..1: how much of the accent ring around the input is showing."""
        return self._focus_level

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:  # noqa: N802
        if watched is self.prompt and event.type() == QEvent.Type.FocusIn:
            self._fade_focus(1.0)
        elif watched is self.prompt and event.type() == QEvent.Type.FocusOut:
            self._fade_focus(0.0)
        elif watched is self.chips and event.type() == QEvent.Type.MouseButtonPress:
            self.focus_prompt()
        return False

    def _fade_focus(self, target: float) -> None:
        def setter(value: float) -> None:
            self._focus_level = value
            if value <= 0 and self._backdrop is not None:
                self._backdrop.set_strong_wanted(self, False)
            self.update()

        if target > 0 and self._backdrop is not None:
            self._backdrop.set_strong_wanted(self, True)
        animate(
            self,
            self._focus_level,
            target,
            setter,
            TOKENS.glass.composer_focus_ms,
            key="focus",
            easing=QEasingCurve.Type.InOutCubic,
        )

    def mousePressEvent(self, event: QMouseEvent) -> None:  # noqa: N802 - Qt naming
        self.focus_prompt()
        super().mousePressEvent(event)

    def focus_prompt(self) -> None:
        """A click anywhere on the block lands in the input, caret at the end."""
        if not self.prompt.isEnabled():
            return
        if not self.prompt.hasFocus():
            self.prompt.moveCursor(QTextCursor.MoveOperation.End)
        self.prompt.setFocus(Qt.FocusReason.MouseFocusReason)
        self._pulse_press()

    def _pulse_press(self) -> None:
        def setter(value: float) -> None:
            self._press_level = value
            self.update()

        animate(self, 1.0, 0.0, setter, TOKENS.motion.base, key="press-ring")

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802 - Qt naming
        super().paintEvent(event)
        hover = hover_level(self)
        if hover <= 0 and self._focus_level <= 0 and self._press_level <= 0:
            return
        rect = self.glass_rect().adjusted(
            HALF_PIXEL, HALF_PIXEL, -HALF_PIXEL, -HALF_PIXEL
        )
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        radius = TOKENS.radii.composer
        if hover > 0:
            soft = QColor(qt_color(TOKENS.chrome_stroke))
            soft.setAlpha(round(soft.alpha() * TOKENS.focus.hover_boost * hover))
            painter.setPen(QPen(soft, 1.0))
            painter.drawRoundedRect(rect, radius, radius)
        level = max(self._focus_level * TOKENS.focus.ring_alpha, self._press_level)
        if level > 0:
            ring = QColor(qt_color(TOKENS.accent))
            ring.setAlpha(round(ring.alpha() * level))
            painter.setPen(QPen(ring, TOKENS.focus.ring_width))
            painter.drawRoundedRect(rect, radius, radius)
        painter.end()

    def set_busy(self, busy: bool) -> None:
        self.send_button.set_busy_state(busy)
        self.prompt.setEnabled(not busy)
        label = GUI_STOP_LABEL if busy else GUI_SEND_LABEL
        icon_color = TOKENS.text_primary if busy else TOKENS.bg_bottom
        set_button_icon(self.send_button, "stop" if busy else "send", icon_color)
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
