"""The strip above the file tree: a refresh button and the hidden-files switch."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPainter, QPaintEvent
from PySide6.QtWidgets import QHBoxLayout, QWidget

from agent_project.consts import (
    GUI_FILES_FULL_TURN,
    GUI_FILES_HIDDEN_TIP,
    GUI_FILES_REFRESH_TIP,
    GUI_FILES_SPIN_MS,
)
from agent_project.gui.animated_button import AnimatedButton
from agent_project.gui.icons import icon_pixmap, set_button_icon
from agent_project.gui.motion import animate
from agent_project.gui.theme import TOKENS

_SPIN_KEY = "files-spin"
_HALF = 2


class SpinButton(AnimatedButton):
    """An icon button that turns its icon once when asked. Still: no motion."""

    def __init__(self, icon_name: str) -> None:
        super().__init__()
        self._icon_name = icon_name
        self._angle = 0.0
        self.spin_animation = None

    def spin(self) -> None:
        """One turn. With reduced motion the icon just stays where it is."""
        self.spin_animation = animate(
            self,
            0.0,
            GUI_FILES_FULL_TURN,
            self._set_angle,
            GUI_FILES_SPIN_MS,
            key=_SPIN_KEY,
        )

    def _set_angle(self, angle: float) -> None:
        self._angle = angle % GUI_FILES_FULL_TURN
        self.update()

    def paintEvent(self, event: QPaintEvent) -> None:  # noqa: N802
        super().paintEvent(event)
        size = TOKENS.layout.icon_size
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.translate(self.width() / _HALF, self.height() / _HALF)
        painter.rotate(self._angle)
        painter.drawPixmap(-size // _HALF, -size // _HALF, icon_pixmap(self._icon_name))
        painter.end()


class FilesHeader(QWidget):
    """Right-aligned glass buttons. It owns no logic; the panel connects them."""

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("files-header")
        side = TOKENS.layout.rail_button
        self.refresh_button = SpinButton("refresh")
        self.refresh_button.setObjectName("icon-button")
        self.refresh_button.setToolTip(GUI_FILES_REFRESH_TIP)
        self.refresh_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.hidden_button = AnimatedButton()
        self.hidden_button.setObjectName("icon-button")
        self.hidden_button.setCheckable(True)
        self.hidden_button.setToolTip(GUI_FILES_HIDDEN_TIP)
        self.hidden_button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        set_button_icon(self.hidden_button, "eye")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, TOKENS.spacing.xs)
        layout.setSpacing(TOKENS.spacing.xs)
        layout.addStretch(1)
        layout.addWidget(self.hidden_button)
        layout.addWidget(self.refresh_button)
        self.setFixedHeight(side + TOKENS.spacing.xs)
