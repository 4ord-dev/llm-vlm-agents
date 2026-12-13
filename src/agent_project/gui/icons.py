"""Monochrome SVG icons drawn into QIcons, tinted from the theme tokens.

Text glyphs sit wherever the font puts them. These icons are centred on their
ink, and a test measures that.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from PySide6.QtCore import QByteArray, QSize, QStandardPaths, Qt
from PySide6.QtGui import QColor, QGuiApplication, QIcon, QPainter, QPixmap
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import QAbstractButton

from agent_project.gui.theme import TOKENS

_STROKE = (
    'fill="none" stroke="currentColor" stroke-width="1.75" '
    'stroke-linecap="round" stroke-linejoin="round"'
)
_FILL = 'fill="currentColor" stroke="none"'
_SHAPES: dict[str, tuple[str, str]] = {
    "plus": (_STROKE, '<path d="M12 5v14M5 12h14"/>'),
    "chevron-down": (_STROKE, '<path d="M6 9l6 6 6-6"/>'),
    "chevron-up": (_STROKE, '<path d="M6 15l6-6 6 6"/>'),
    "mic": (
        _STROKE,
        '<rect x="9" y="3" width="6" height="11" rx="3"/>'
        '<path d="M6 11a6 6 0 0 0 12 0M12 17v4"/>',
    ),
    "mic-active": (
        _STROKE,
        '<path d="M4 10v4M8 7v10M12 4v16M16 7v10M20 10v4"/>',
    ),
    "send": (_STROKE, '<path d="M12 19V5M5.5 11.5L12 5l6.5 6.5"/>'),
    "stop": (_FILL, '<rect x="6.5" y="6.5" width="11" height="11" rx="2"/>'),
    "new-chat": (
        _STROKE,
        '<path d="M11 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-5"/>'
        '<path d="M17.5 3.5l3 3L12 15l-4 1 1-4z"/>',
    ),
    "chats": (_STROKE, '<path d="M4 7h16M4 12h16M4 17h16"/>'),
    "workspace": (
        _STROKE,
        '<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2'
        'H5a2 2 0 0 1-2-2z"/>',
    ),
    "file": (
        _STROKE,
        '<path d="M7 3h7l5 5v11a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2z"/>'
        '<path d="M14 3v5h5"/>',
    ),
    "settings": (
        _STROKE,
        '<path d="M4 8h16M4 16h16"/><circle cx="9" cy="8" r="2.2"/>'
        '<circle cx="15" cy="16" r="2.2"/>',
    ),
    "more": (
        _FILL,
        '<circle cx="5.5" cy="12" r="1.7"/><circle cx="12" cy="12" r="1.7"/>'
        '<circle cx="18.5" cy="12" r="1.7"/>',
    ),
    "devices": (
        _STROKE,
        '<rect x="4" y="5" width="16" height="11" rx="2"/><path d="M2.5 20h19"/>',
    ),
    "ports": (
        _STROKE,
        '<path d="M8 3v5M16 3v5M6 8h12v3a6 6 0 0 1-12 0zM12 17v4"/>',
    ),
    "bluetooth": (_STROKE, '<path d="M7 7l10 10-5 5V2l5 5L7 17"/>'),
    "lock": (
        _STROKE,
        '<rect x="5" y="11" width="14" height="9" rx="2"/>'
        '<path d="M8 11V8a4 4 0 0 1 8 0v3"/>',
    ),
    "headphones": (
        _STROKE,
        '<path d="M4 15v-3a8 8 0 0 1 16 0v3"/>'
        '<rect x="3.5" y="14" width="4" height="6" rx="1.5"/>'
        '<rect x="16.5" y="14" width="4" height="6" rx="1.5"/>',
    ),
    "phone": (
        _STROKE,
        '<rect x="7" y="3" width="10" height="18" rx="2.5"/><path d="M11 18h2"/>',
    ),
    "printer": (
        _STROKE,
        '<path d="M7 9V4h10v5M7 17H5a1 1 0 0 1-1-1v-5a2 2 0 0 1 2-2h12a2 2 0 0 1 '
        '2 2v5a1 1 0 0 1-1 1h-2"/><rect x="7" y="14" width="10" height="6"/>',
    ),
    "watch": (
        _STROKE,
        '<rect x="7" y="7" width="10" height="10" rx="3"/>'
        '<path d="M9 7l.7-4h4.6l.7 4M9 17l.7 4h4.6l.7-4"/>',
    ),
    "usage": (
        _STROKE,
        '<path d="M4 4v16h16"/><path d="M8.5 16v-4M12.5 16V8M16.5 16v-6"/>',
    ),
    "milestones": (_STROKE, '<path d="M5 21V4M5 4h12l-2.5 4L17 12H5"/>'),
    "refresh": (
        _STROKE,
        '<path d="M3 12a9 9 0 0 1 9-9 9.75 9.75 0 0 1 6.74 2.74L21 8M21 3v5h-5"/>'
        '<path d="M21 12a9 9 0 0 1-9 9 9.75 9.75 0 0 1-6.74-2.74L3 16M8 16H3v5"/>',
    ),
    "eye": (
        _STROKE,
        '<path d="M2 12s3.6-7 10-7 10 7 10 7-3.6 7-10 7-10-7-10-7z"/>'
        '<circle cx="12" cy="12" r="3"/>',
    ),
}
# (dx, dy) in the 24-unit box that moves the ink centroid to the centre.
_OFFSETS: dict[str, tuple[float, float]] = {
    "send": (0.0, 2.04),
    "workspace": (0.23, -0.44),
    "devices": (0.0, -1.31),
    "ports": (-0.06, 1.25),
    "bluetooth": (-0.46, 0.0),
    "milestones": (2.23, 2.59),
    "usage": (1.68, -2.7),
    "lock": (0.0, -1.01),
    "headphones": (0.0, -0.77),
    "phone": (0.0, -0.3),
    "printer": (0.0, -0.34),
}
_VIEW = 24
_CHEVRON_PX = 10
_CHEVRON_FOLDER = "agentic-chevrons"
_RENDER_SCALE = 2


def icon_names() -> list[str]:
    return list(_SHAPES)


def _svg(name: str, color: QColor) -> bytes:
    attributes, body = _SHAPES[name]
    dx, dy = _OFFSETS.get(name, (0.0, 0.0))
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {_VIEW} {_VIEW}">'
        f'<g {attributes} transform="translate({dx} {dy})">{body}</g></svg>'
    )
    return svg.replace("currentColor", color.name(QColor.NameFormat.HexRgb)).encode()


@lru_cache(maxsize=256)
def _pixmap(name: str, rgba: tuple[int, int, int, int], size: int) -> QPixmap:
    color = QColor(*rgba)
    renderer = QSvgRenderer(QByteArray(_svg(name, color)))
    pixels = size * _RENDER_SCALE
    pixmap = QPixmap(pixels, pixels)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    renderer.render(painter)
    painter.end()
    pixmap.setDevicePixelRatio(_RENDER_SCALE)
    return pixmap


def chevron_files() -> dict[str, str]:
    """PNG files of the two chevrons for the style sheet, whose `image:` needs a path.

    Written once per tint into the cache folder; empty without a GUI application.
    """
    if QGuiApplication.instance() is None:
        return {}
    folder = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation))
    folder = folder / _CHEVRON_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    tint = TOKENS.text_secondary
    files: dict[str, str] = {}
    for name in ("chevron-down", "chevron-up"):
        target = folder / f"{name}-{QColor(*tint).name()[1:]}.png"
        if not target.is_file():
            _pixmap(name, tint, _CHEVRON_PX).save(str(target))
        files[name] = target.as_posix()
    return files


def icon_pixmap(
    name: str,
    color: tuple[int, int, int, int] | None = None,
    size: int | None = None,
) -> QPixmap:
    """The icon as a pixmap at `size` logical pixels (twice that in pixels)."""
    return _pixmap(name, color or TOKENS.text_primary, size or TOKENS.layout.icon_size)


def icon(name: str, color: tuple[int, int, int, int] | None = None) -> QIcon:
    """A QIcon for buttons: normal and disabled tints."""
    result = QIcon()
    result.addPixmap(icon_pixmap(name, color), QIcon.Mode.Normal)
    result.addPixmap(icon_pixmap(name, TOKENS.text_muted), QIcon.Mode.Disabled)
    return result


def set_button_icon(
    button: QAbstractButton,
    name: str,
    color: tuple[int, int, int, int] | None = None,
) -> None:
    """Show an icon on a button with no text, at the standard size."""
    button.setText("")
    button.setIcon(icon(name, color))
    button.setIconSize(QSize(TOKENS.layout.icon_size, TOKENS.layout.icon_size))
    button.setProperty("iconName", name)


def ink_centroid(pixmap: QPixmap, threshold: int = 128) -> tuple[float, float]:
    """Centre of the pixels with alpha above `threshold`, in logical pixels."""
    image = pixmap.toImage()
    xs = ys = count = 0
    for y in range(image.height()):
        for x in range(image.width()):
            if image.pixelColor(x, y).alpha() > threshold:
                xs += x
                ys += y
                count += 1
    if not count:
        return 0.0, 0.0
    ratio = pixmap.devicePixelRatio()
    return (xs / count + 0.5) / ratio, (ys / count + 0.5) / ratio
