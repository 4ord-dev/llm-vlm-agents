"""The ffmpeg binary Agentic ships. Never the one from PATH or Homebrew."""

from __future__ import annotations

import os
from pathlib import Path

from agent_project.consts import ENV_FFMPEG

_BUNDLE_DIR = "imageio_ffmpeg"
_MISSING = "bundled ffmpeg is missing"


def ffmpeg_exe() -> str:
    """The override path, or the imageio-ffmpeg binary. Missing is an error."""
    override = os.environ.get(ENV_FFMPEG, "").strip()
    if override:
        if Path(override).is_file():
            return override
        raise FileNotFoundError(override)
    return _bundled_exe()


def ffmpeg_datas() -> list[tuple[str, str]]:
    """PyInstaller datas. A missing binary fails the build."""
    try:
        path = _bundled_exe()
    except FileNotFoundError as error:
        raise RuntimeError(_MISSING) from error
    return [(path, _BUNDLE_DIR)]


def _bundled_exe() -> str:
    import imageio_ffmpeg

    path = imageio_ffmpeg.get_ffmpeg_exe()
    if not path or not Path(path).is_file():
        raise FileNotFoundError(path or _MISSING)
    return path
