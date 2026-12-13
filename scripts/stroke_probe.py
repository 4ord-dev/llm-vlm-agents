"""Measure outline dots on themed widgets. Offscreen only; nothing is shown.

Usage: uv run python scripts/stroke_probe.py
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtCore import QPoint, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPen  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QApplication,
    QFrame,
    QLabel,
    QLineEdit,
    QPushButton,
    QWidget,
)

from agent_project.gui.mode_hint import ModeHint  # noqa: E402
from agent_project.gui.panels import GlassPanel  # noqa: E402
from agent_project.gui.stroke import DOT_DELTA, join_excess  # noqa: E402
from agent_project.gui.theme import TOKENS, build_qss, qt_color  # noqa: E402

PAD = 12
DPRS = (1, 2)
MIN_SIDE = 36
MIN_WIDE = 96
OPAQUE = "rgba(255, 255, 255, 255)"


def render_widget(widget: QWidget, dpr: int) -> QImage:
    """Rasterise one widget onto black at a device pixel ratio."""
    widget.ensurePolished()
    widget.adjustSize()
    if widget.width() < PAD or widget.height() < PAD:
        widget.resize(
            max(widget.sizeHint().width(), MIN_WIDE),
            max(widget.sizeHint().height(), MIN_SIDE),
        )
    image = QImage(
        widget.width() * dpr,
        widget.height() * dpr,
        QImage.Format.Format_ARGB32_Premultiplied,
    )
    image.setDevicePixelRatio(dpr)
    image.fill(Qt.GlobalColor.black)
    painter = QPainter(image)
    widget.render(painter, QPoint(0, 0))
    painter.end()
    return image


def _host(widget: QWidget) -> QWidget:
    widget.setStyleSheet(build_qss())
    widget.show()
    QApplication.processEvents()
    return widget


def _button(name: str, text: str, checked: bool = False) -> QPushButton:
    button = QPushButton(text)
    if name:
        button.setObjectName(name)
    button.setCheckable(checked)
    button.setChecked(checked)
    return button


def samples() -> list[tuple[str, QWidget]]:
    """The dotted candidates and the outlines that already look clean."""
    pill = _button("pill", "Editing")
    folder = _button("icon-button", "")
    folder.setFixedSize(TOKENS.layout.rail_button, TOKENS.layout.rail_button)
    folder.setCheckable(True)
    folder.setChecked(True)
    tile = QFrame()
    tile.setObjectName("attach-tile")
    tile.setFixedSize(72, 72)
    toast = QLabel("Saved")
    toast.setObjectName("toast")
    card = QFrame()
    card.setObjectName("bt-card")
    card.setFixedSize(180, 64)
    chip = _button("suggestion", "Summarise")
    tag = _button("cite", "notes.md")
    bubble = QFrame()
    bubble.setObjectName("bubble-out")
    bubble.setFixedSize(160, 48)
    field = QLineEdit("Name")
    plain = _button("", "Save")
    hint_host = QWidget()
    hint_host.resize(280, 80)
    hint = ModeHint(hint_host, pill)
    hint.resize(hint.sizeHint())
    hint.move(20, 20)
    hint.show()
    composer = GlassPanel(TOKENS.radii.composer, strong=True)
    composer.resize(420, 88)
    return [
        ("pill", pill),
        ("folder", folder),
        ("attach-tile", tile),
        ("toast", toast),
        ("bt-card", card),
        ("chip", chip),
        ("tag", tag),
        ("bubble", bubble),
        ("line-edit", field),
        ("button", plain),
        ("mode-hint", hint_host),
        ("composer", composer),
    ]


def _opaque_control() -> QPushButton:
    button = QPushButton("Opaque")
    button.setStyleSheet(
        "QPushButton {"
        f"background: black; color: white; border: 1px solid {OPAQUE};"
        "border-radius: 12px; padding: 8px 16px; }"
    )
    return button


def _painted_control(antialias: bool) -> QWidget:
    class _Box(QWidget):
        def paintEvent(self, _event) -> None:  # noqa: N802
            painter = QPainter(self)
            if antialias:
                painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            path = QPainterPath()
            path.addRoundedRect(self.rect().adjusted(1, 1, -1, -1), 12, 12)
            painter.fillPath(path, QColor(0, 0, 0))
            painter.setPen(QPen(qt_color(TOKENS.glass_stroke), 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)
            painter.end()

    box = _Box()
    box.setFixedSize(120, 40)
    return box


def _dump(image: QImage, name: str, dpr: int) -> None:
    folder = Path("/tmp/stroke-probe")
    folder.mkdir(parents=True, exist_ok=True)
    image.save(str(folder / f"{name}-dpr{dpr}.png"))
    crop = image.copy(0, 0, min(48 * dpr, image.width()), min(24 * dpr, image.height()))
    crop.save(str(folder / f"{name}-dpr{dpr}-corner.png"))


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(build_qss())
    rows = samples() + [
        ("opaque-qss", _opaque_control()),
        ("painted-aa", _painted_control(True)),
        ("painted-alias", _painted_control(False)),
    ]
    for _name, widget in rows:
        _host(widget)
    for dpr in DPRS:
        print(f"dpr {dpr}")
        for name, widget in rows:
            image = render_widget(widget, dpr)
            _dump(image, name, dpr)
            excess = join_excess(image)
            flag = " DOT" if excess >= DOT_DELTA else ""
            print(f"  {name:14} excess {excess:3d}{flag}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
