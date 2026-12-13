"""Numbers, labels and keys of the zoomable image and SVG views."""

from __future__ import annotations

LABEL_FIT = "Fit"
LABEL_ACTUAL_SIZE = "100%"
FIT_BUTTON_NAME = "zoom-fit"
ACTUAL_BUTTON_NAME = "zoom-actual"
IMAGE_BROKEN_MESSAGE = "Cannot open this image"

KEY_FIT = "Ctrl+0"
KEY_ACTUAL = "Ctrl+1"

SCALE_ACTUAL = 1.0
SCALE_MIN = 0.02
SCALE_MAX = 32.0
SCALE_EPSILON = 0.001
WHEEL_ZOOM_BASE = 1.0015
PERCENT = 100
HALF = 2

CHECK_TILE_PX = 12
CHECK_LIGHT = (236, 236, 236, 255)
CHECK_DARK = (204, 204, 204, 255)

BADGE_MS = 900
BADGE_PAD_PX = 8
BADGE_MARGIN_PX = 10
BADGE_RADIUS_PX = 8
BADGE_FILL = (20, 22, 28, 200)
BADGE_TEXT = (240, 242, 246, 255)

SVG_FALLBACK_SIZE = (300, 150)
SVG_NOT_DRAWABLE = "Not a drawable SVG"
SVG_ERROR_TITLE = "This SVG cannot be drawn"
SVG_ERROR_LINE = "Line {line}: {message}"
LABEL_OPEN_EDITING = "Open Editing"
SVG_ERROR_NAME = "svg-error"
OPEN_EDITING_BUTTON_NAME = "svg-open-editing"
