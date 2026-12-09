"""The smoothstep ramp behind the transcript's transparent edge fades."""

from __future__ import annotations

FULL_ALPHA = 255


def smoothstep(value: float) -> float:
    """0 at 0, 1 at 1, flat at both ends."""
    return value * value * (3.0 - 2.0 * value)


def edge_alpha(distance: float) -> int:
    """How opaque the transcript is at `distance` from a border (1 = fully inside)."""
    return round(FULL_ALPHA * smoothstep(min(max(distance, 0.0), 1.0)))
