"""One soft drop shadow per panel size: blurred once, cached, never banded."""

from __future__ import annotations

from functools import lru_cache

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap

BLUR_PASSES = 2
DOWNSCALE = 4
_state = {"builds": 0}


def builds() -> int:
    """How many shadow pixmaps were rendered so far (tests watch this)."""
    return _state["builds"]


def soften(
    image: QImage, downscale: int = DOWNSCALE, passes: int = BLUR_PASSES
) -> QImage:
    """A cheap blur: shrink and enlarge with smooth filtering, a few times."""
    blurred = image
    for _ in range(passes):
        small = blurred.scaled(
            max(blurred.width() // downscale, 1),
            max(blurred.height() // downscale, 1),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
        blurred = small.scaled(
            image.size(),
            Qt.AspectRatioMode.IgnoreAspectRatio,
            Qt.TransformationMode.SmoothTransformation,
        )
    return blurred


@lru_cache(maxsize=32)
def shadow_pixmap(
    width: int, height: int, radius: int, blur: int, alpha: int
) -> QPixmap:
    """Shadow of a `width` x `height` rounded rect, padded by `blur` on every side."""
    _state["builds"] += 1
    image = QImage(
        width + 2 * blur, height + 2 * blur, QImage.Format.Format_ARGB32_Premultiplied
    )
    image.fill(Qt.GlobalColor.transparent)
    painter = QPainter(image)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor(0, 0, 0, alpha))
    painter.drawRoundedRect(QRectF(blur, blur, width, height), radius, radius)
    painter.end()
    return QPixmap.fromImage(soften(image))
